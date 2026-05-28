from pydantic import BaseModel, Field
from typing import Optional


class ReducirStockRequest(BaseModel):
    cantidad: int = Field(..., ge=1)


class RestaurarStockRequest(BaseModel):
    cantidad: int = Field(..., ge=1)


class InventarioResponse(BaseModel):
    id: int
    juego_id: int
    sede: str
    stock_fisico: int
    stock_virtual: int
    updated_at: str
    catalogo_disponible: Optional[bool] = True
    nota: Optional[str] = None
    juego: Optional[dict] = None
