from pydantic import BaseModel, Field
from typing import Literal, Optional


class OrdenCreate(BaseModel):
    juego_id: int
    cantidad: int = Field(..., ge=1)
    cliente_id: str
    canal: Literal["online", "presencial"]
    metodo_pago: Literal["tarjeta", "efectivo", "transferencia"]
    simular_fallo_pago: bool = False


class OrdenResponse(BaseModel):
    id: int
    juego_id: int
    cantidad: int
    total: float
    estado: str
    cliente_id: str
    canal: str
    metodo_pago: str
    error_detalle: Optional[str] = None
    created_at: str
