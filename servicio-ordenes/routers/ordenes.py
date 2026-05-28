import asyncio
import logging
import os

import aiosqlite
import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from database import DB_PATH
from models import OrdenCreate, OrdenResponse

logger = logging.getLogger("ordenes")
router = APIRouter()

INVENTARIO_URL = os.getenv("INVENTARIO_URL", "http://servicio-inventario:3002")
PAGOS_URL = os.getenv("PAGOS_URL", "http://servicio-pagos:3004")
NOTIFICACIONES_URL = os.getenv("NOTIFICACIONES_URL", "http://servicio-notificaciones:3005")

TIMEOUT = 10.0


def _row_to_dict(row: aiosqlite.Row) -> dict:
    return dict(row)


async def _actualizar_orden(orden_id: int, estado: str, error_detalle: str | None = None):
    async with aiosqlite.connect(DB_PATH) as db:
        if error_detalle:
            await db.execute(
                "UPDATE ordenes SET estado=?, error_detalle=? WHERE id=?",
                (estado, error_detalle, orden_id),
            )
        else:
            await db.execute("UPDATE ordenes SET estado=? WHERE id=?", (estado, orden_id))
        await db.commit()


async def _notificar(tipo: str, mensaje: str, datos: dict):
    """Fire-and-forget: notificar al servicio de notificaciones."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(
                f"{NOTIFICACIONES_URL}/notificaciones",
                json={"tipo": tipo, "mensaje": mensaje, "datos": datos},
            )
        logger.info(f"Notificación enviada: tipo={tipo}")
    except Exception as exc:
        logger.warning(f"No se pudo enviar notificación tipo={tipo}: {exc}")


@router.post("/ordenes", status_code=201)
async def crear_orden(orden: OrdenCreate):
    logger.info(f"Nueva orden: juego_id={orden.juego_id}, cantidad={orden.cantidad}, cliente={orden.cliente_id}")

    # PASO 1 — Crear orden en estado "pendiente"
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """INSERT INTO ordenes (juego_id, cantidad, total, estado, cliente_id, canal, metodo_pago)
               VALUES (?, ?, ?, 'pendiente', ?, ?, ?)""",
            (orden.juego_id, orden.cantidad, 0.0, orden.cliente_id, orden.canal, orden.metodo_pago),
        )
        await db.commit()
        orden_id = cursor.lastrowid
    logger.info(f"Orden creada id={orden_id} en estado pendiente")

    # PASO 2 — Verificar inventario
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp_inv = await client.get(f"{INVENTARIO_URL}/inventario/{orden.juego_id}")
    except Exception as exc:
        logger.error(f"Error llamando inventario: {exc}")
        await _actualizar_orden(orden_id, "cancelada", "Sin stock disponible")
        raise HTTPException(
            status_code=422,
            detail={"error": "Sin stock disponible", "codigo": "SIN_STOCK"},
        )

    if resp_inv.status_code != 200:
        logger.warning(f"Inventario retornó {resp_inv.status_code} para juego_id={orden.juego_id}")
        await _actualizar_orden(orden_id, "cancelada", "Sin stock disponible")
        raise HTTPException(
            status_code=422,
            detail={"error": "Sin stock disponible", "codigo": "SIN_STOCK"},
        )

    inv_data = resp_inv.json()
    stock_total = inv_data.get("stock_fisico", 0) + inv_data.get("stock_virtual", 0)
    if stock_total < orden.cantidad:
        logger.warning(f"Stock insuficiente: disponible={stock_total}, solicitado={orden.cantidad}")
        await _actualizar_orden(orden_id, "cancelada", "Sin stock disponible")
        raise HTTPException(
            status_code=422,
            detail={"error": "Sin stock disponible", "codigo": "SIN_STOCK"},
        )

    # PASO 3 — Calcular total
    precio = 0.0
    juego_data = inv_data.get("juego")
    if juego_data:
        precio = juego_data.get("precio", 0.0)
    total = precio * orden.cantidad
    logger.info(f"Total calculado: precio={precio}, cantidad={orden.cantidad}, total={total}")

    # Actualizar total en BD
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE ordenes SET total=? WHERE id=?", (total, orden_id))
        await db.commit()

    # PASO 4 — Procesar pago
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp_pago = await client.post(
                f"{PAGOS_URL}/pagos/procesar",
                json={
                    "orden_id": str(orden_id),
                    "monto": total if total > 0 else 0.01,
                    "metodo_pago": orden.metodo_pago,
                    "simular_fallo": orden.simular_fallo_pago,
                },
            )
    except Exception as exc:
        logger.error(f"Error llamando servicio de pagos: {exc}")
        await _actualizar_orden(orden_id, "fallida", "Error de comunicación con el servicio de pagos")
        asyncio.create_task(
            _notificar("pago_fallido", f"Error de comunicación con pagos para orden {orden_id}", {"orden_id": orden_id})
        )
        raise HTTPException(
            status_code=402,
            detail={"error": "Error de comunicación con el servicio de pagos", "codigo": "ERROR_PAGO"},
        )

    if resp_pago.status_code != 200:
        pago_error = resp_pago.json()
        error_msg = pago_error.get("detail", {})
        if isinstance(error_msg, dict):
            error_msg = error_msg.get("error", "Pago rechazado")
        else:
            error_msg = str(error_msg)
        logger.warning(f"Pago rechazado para orden id={orden_id}: {error_msg}")
        await _actualizar_orden(orden_id, "fallida", error_msg)
        asyncio.create_task(
            _notificar("pago_fallido", f"Pago rechazado para orden {orden_id}: {error_msg}", {"orden_id": orden_id})
        )
        raise HTTPException(
            status_code=402,
            detail={"error": error_msg, "codigo": "PAGO_RECHAZADO"},
        )

    logger.info(f"Pago aprobado para orden id={orden_id}")

    # PASO 5 — Reducir stock
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            await client.put(
                f"{INVENTARIO_URL}/inventario/{orden.juego_id}/reducir",
                json={"cantidad": orden.cantidad},
            )
        logger.info(f"Stock reducido juego_id={orden.juego_id} cantidad={orden.cantidad}")
    except Exception as exc:
        logger.error(f"Error reduciendo stock (pago ya procesado): {exc}")
        # Stock no se redujo pero pago fue exitoso — registrar el problema pero confirmar la orden

    # PASO 6 — Actualizar orden a "confirmada"
    await _actualizar_orden(orden_id, "confirmada")

    # PASO 7 — Notificar (fire-and-forget)
    asyncio.create_task(
        _notificar(
            "orden_confirmada",
            f"Orden {orden_id} confirmada para cliente {orden.cliente_id}",
            {"orden_id": orden_id, "cliente_id": orden.cliente_id, "total": total},
        )
    )

    # PASO 8 — Retornar orden confirmada
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM ordenes WHERE id=?", (orden_id,))
        row = await cursor.fetchone()

    logger.info(f"Orden {orden_id} completada exitosamente")
    return _row_to_dict(row)


@router.get("/ordenes", response_model=list[OrdenResponse])
async def listar_ordenes():
    logger.info("Listando todas las órdenes")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM ordenes ORDER BY id DESC")
        rows = await cursor.fetchall()
    return [_row_to_dict(r) for r in rows]


@router.get("/ordenes/{orden_id}", response_model=OrdenResponse)
async def obtener_orden(orden_id: int):
    logger.info(f"Consultando orden id={orden_id}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM ordenes WHERE id=?", (orden_id,))
        row = await cursor.fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"error": f"Orden con id={orden_id} no encontrada", "codigo": "ORDEN_NO_ENCONTRADA"},
        )
    return _row_to_dict(row)
