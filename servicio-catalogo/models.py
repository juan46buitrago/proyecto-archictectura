from pydantic import BaseModel
from typing import Literal, Optional


class JuegoCreate(BaseModel):
    titulo: str
    consola: str
    genero: str
    precio: float
    tipo: Literal["fisico", "digital"]


class JuegoResponse(BaseModel):
    id: int
    titulo: str
    consola: str
    genero: str
    precio: float
    tipo: str
    disponible: bool
    created_at: str
