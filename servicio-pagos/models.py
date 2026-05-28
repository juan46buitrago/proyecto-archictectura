from pydantic import BaseModel
from typing import Literal, Optional


class PagoRequest(BaseModel):
    orden_id: str
    monto: float
    metodo_pago: Literal["tarjeta", "efectivo", "transferencia"]
    simular_fallo: bool = False


class PagoResponse(BaseModel):
    exito: bool
    transaccion_id: str
    orden_id: str
    monto: float
    metodo_pago: str
    estado: str
    timestamp: str
