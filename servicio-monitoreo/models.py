from pydantic import BaseModel
from typing import Optional


class ServicioStatus(BaseModel):
    nombre: str
    url: str
    estado: str          # "ok" | "error" | "timeout"
    codigo_http: Optional[int] = None
    tiempo_ms: float
    timestamp: str
    detalle: Optional[str] = None


class StatusGeneral(BaseModel):
    estado_global: str   # "ok" | "degradado" | "critico"
    total_servicios: int
    servicios_ok: int
    servicios_error: int
    servicios: list[ServicioStatus]
    timestamp: str
