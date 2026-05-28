import logging
import traceback
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from routers import notificaciones

logging.basicConfig(
    level=logging.INFO,
    format="[%(name)s] %(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("notificaciones")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Iniciando servicio-notificaciones en puerto 3005")
    yield
    logger.info("Cerrando servicio-notificaciones")


app = FastAPI(title="Servicio Notificaciones - Videojuegos", lifespan=lifespan)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Error no controlado: {traceback.format_exc()}")
    return JSONResponse(
        status_code=500,
        content={"error": "Error interno del servidor", "codigo": "ERROR_INTERNO"},
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"Request: {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"Response: {request.method} {request.url.path} → {response.status_code}")
    return response


app.include_router(notificaciones.router)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "servicio": "notificaciones",
        "timestamp": datetime.utcnow().isoformat(),
    }
