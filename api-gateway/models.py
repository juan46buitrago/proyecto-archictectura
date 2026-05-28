from pydantic import BaseModel
from typing import Optional


class HealthServicio(BaseModel):
    status: str
    code: Optional[int] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    servicio: str
    servicios: dict
    timestamp: str
