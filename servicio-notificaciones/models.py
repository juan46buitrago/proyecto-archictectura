from pydantic import BaseModel
from typing import Optional


class NotificacionCreate(BaseModel):
    tipo: str
    mensaje: str
    datos: dict = {}


class NotificacionResponse(BaseModel):
    id: int
    tipo: str
    mensaje: str
    datos: dict
    timestamp: str
