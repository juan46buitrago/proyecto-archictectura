import logging
import os
from datetime import datetime

from fastapi import APIRouter

from models import NotificacionCreate, NotificacionResponse

logger = logging.getLogger("notificaciones")
router = APIRouter()

# Almacenamiento en memoria
_notificaciones: list[dict] = []
_counter: int = 0

LOG_DIR = os.getenv("LOG_DIR", "/app/data")
LOG_FILE = os.path.join(LOG_DIR, "notifications.log")


def _write_log(notif: dict):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(
                f"[{notif['timestamp']}] id={notif['id']} tipo={notif['tipo']} "
                f"mensaje={notif['mensaje']} datos={notif['datos']}\n"
            )
    except Exception as exc:
        logger.warning(f"No se pudo escribir al log: {exc}")


@router.post("/notificaciones", status_code=201)
async def registrar_notificacion(notif: NotificacionCreate):
    global _counter
    _counter += 1
    nueva = {
        "id": _counter,
        "tipo": notif.tipo,
        "mensaje": notif.mensaje,
        "datos": notif.datos,
        "timestamp": datetime.utcnow().isoformat(),
    }
    _notificaciones.append(nueva)
    _write_log(nueva)
    logger.info(f"Notificación registrada id={_counter} tipo={notif.tipo}")
    return nueva


@router.get("/notificaciones", response_model=list[NotificacionResponse])
async def listar_notificaciones():
    logger.info(f"Listando {len(_notificaciones)} notificaciones en memoria")
    return _notificaciones
