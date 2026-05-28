import logging
import uuid
from datetime import datetime

import aiosqlite
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from database import DB_PATH
from models import PagoRequest, PagoResponse

logger = logging.getLogger("pagos")
router = APIRouter()


@router.post("/pagos/procesar")
async def procesar_pago(pago: PagoRequest):
    logger.info(f"Procesando pago: orden_id={pago.orden_id}, monto={pago.monto}, metodo={pago.metodo_pago}")

    if pago.monto <= 0:
        logger.warning(f"Monto inválido: {pago.monto}")
        raise HTTPException(
            status_code=400,
            detail={"error": "El monto debe ser mayor a cero", "codigo": "MONTO_INVALIDO"},
        )

    if pago.simular_fallo:
        logger.warning(f"Pago rechazado (simulado) para orden_id={pago.orden_id}")
        raise HTTPException(
            status_code=402,
            detail={"error": "Pago rechazado por la entidad bancaria", "codigo": "PAGO_RECHAZADO"},
        )

    transaccion_id = str(uuid.uuid4())
    timestamp = datetime.utcnow().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO pagos (transaccion_id, orden_id, monto, metodo_pago, estado) VALUES (?, ?, ?, ?, ?)",
            (transaccion_id, str(pago.orden_id), pago.monto, pago.metodo_pago, "aprobado"),
        )
        await db.commit()

    logger.info(f"Pago aprobado: transaccion_id={transaccion_id}, orden_id={pago.orden_id}")
    return {
        "exito": True,
        "transaccion_id": transaccion_id,
        "orden_id": pago.orden_id,
        "monto": pago.monto,
        "metodo_pago": pago.metodo_pago,
        "estado": "aprobado",
        "timestamp": timestamp,
    }


@router.get("/pagos/{transaccion_id}")
async def obtener_pago(transaccion_id: str):
    logger.info(f"Consultando pago transaccion_id={transaccion_id}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM pagos WHERE transaccion_id = ?", (transaccion_id,)
        )
        row = await cursor.fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"error": f"Pago con transaccion_id={transaccion_id} no encontrado", "codigo": "PAGO_NO_ENCONTRADO"},
        )
    return dict(row)
