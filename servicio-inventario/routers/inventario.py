import logging
import os

import aiosqlite
import httpx
from fastapi import APIRouter, HTTPException

from database import DB_PATH
from models import ReducirStockRequest, RestaurarStockRequest, InventarioResponse

logger = logging.getLogger("inventario")
router = APIRouter()

CATALOGO_URL = os.getenv("CATALOGO_URL", "http://servicio-catalogo:3001")


async def _fetch_catalogo(juego_id: int) -> tuple[dict | None, bool]:
    """Retorna (datos_juego, catalogo_disponible)."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{CATALOGO_URL}/juegos/{juego_id}")
            if resp.status_code == 200:
                logger.info(f"Catálogo: juego id={juego_id} obtenido correctamente")
                return resp.json(), True
            logger.warning(f"Catálogo respondió {resp.status_code} para juego id={juego_id}")
            return None, False
    except Exception as exc:
        logger.warning(f"Catálogo no disponible: {exc}")
        return None, False


def _row_to_dict(row: aiosqlite.Row) -> dict:
    return dict(row)


@router.get("/inventario", response_model=list[InventarioResponse])
async def listar_inventario():
    logger.info("Listando inventario completo")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM inventario ORDER BY juego_id")
        rows = await cursor.fetchall()
    return [_row_to_dict(r) for r in rows]


@router.get("/inventario/{juego_id}", response_model=InventarioResponse)
async def obtener_inventario(juego_id: int):
    logger.info(f"Consultando inventario juego_id={juego_id}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM inventario WHERE juego_id = ?", (juego_id,))
        row = await cursor.fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"error": f"No hay inventario para juego_id={juego_id}", "codigo": "INVENTARIO_NO_ENCONTRADO"},
        )

    data = _row_to_dict(row)

    juego, catalogo_ok = await _fetch_catalogo(juego_id)
    if catalogo_ok:
        data["catalogo_disponible"] = True
        data["juego"] = juego
    else:
        data["catalogo_disponible"] = False
        data["nota"] = "Datos de catálogo no disponibles temporalmente"

    return data


@router.put("/inventario/{juego_id}/reducir")
async def reducir_stock(juego_id: int, body: ReducirStockRequest):
    logger.info(f"Reduciendo stock juego_id={juego_id} cantidad={body.cantidad}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM inventario WHERE juego_id = ?", (juego_id,))
        row = await cursor.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail={"error": f"No hay inventario para juego_id={juego_id}", "codigo": "INVENTARIO_NO_ENCONTRADO"},
            )

        data = dict(row)
        stock_total = data["stock_fisico"] + data["stock_virtual"]
        if stock_total < body.cantidad:
            raise HTTPException(
                status_code=422,
                detail={"error": "Stock insuficiente", "codigo": "STOCK_INSUFICIENTE"},
            )

        # Reducir primero stock_fisico, luego virtual
        nuevo_fisico = data["stock_fisico"]
        nuevo_virtual = data["stock_virtual"]
        restante = body.cantidad
        if nuevo_fisico >= restante:
            nuevo_fisico -= restante
        else:
            restante -= nuevo_fisico
            nuevo_fisico = 0
            nuevo_virtual -= restante

        await db.execute(
            "UPDATE inventario SET stock_fisico=?, stock_virtual=?, updated_at=datetime('now') WHERE juego_id=?",
            (nuevo_fisico, nuevo_virtual, juego_id),
        )
        await db.commit()
        cursor2 = await db.execute("SELECT * FROM inventario WHERE juego_id=?", (juego_id,))
        updated = dict(await cursor2.fetchone())

    logger.info(f"Stock reducido juego_id={juego_id}: fisico={nuevo_fisico}, virtual={nuevo_virtual}")
    return updated


@router.put("/inventario/{juego_id}/restaurar")
async def restaurar_stock(juego_id: int, body: RestaurarStockRequest):
    logger.info(f"Restaurando stock juego_id={juego_id} cantidad={body.cantidad}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM inventario WHERE juego_id = ?", (juego_id,))
        row = await cursor.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail={"error": f"No hay inventario para juego_id={juego_id}", "codigo": "INVENTARIO_NO_ENCONTRADO"},
            )

        data = dict(row)
        # Restaurar en stock_fisico si el juego era físico, virtual si era digital
        if data["stock_virtual"] > 0 or data["stock_fisico"] == 0:
            nuevo_virtual = data["stock_virtual"] + body.cantidad
            nuevo_fisico = data["stock_fisico"]
        else:
            nuevo_fisico = data["stock_fisico"] + body.cantidad
            nuevo_virtual = data["stock_virtual"]

        await db.execute(
            "UPDATE inventario SET stock_fisico=?, stock_virtual=?, updated_at=datetime('now') WHERE juego_id=?",
            (nuevo_fisico, nuevo_virtual, juego_id),
        )
        await db.commit()
        cursor2 = await db.execute("SELECT * FROM inventario WHERE juego_id=?", (juego_id,))
        updated = dict(await cursor2.fetchone())

    logger.info(f"Stock restaurado juego_id={juego_id}: fisico={nuevo_fisico}, virtual={nuevo_virtual}")
    return updated
