import asyncio
import logging
import traceback
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from database import init_db
from routers import monitoreo
from routers.monitoreo import verificar_todos

logging.basicConfig(
    level=logging.INFO,
    format="[%(name)s] %(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("monitoreo")

INTERVALO_SEGUNDOS = 30


async def _tarea_monitoreo():
    """Background task: ping a todos los servicios cada INTERVALO_SEGUNDOS."""
    # Esperar un poco al arranque para que los demás servicios levanten
    await asyncio.sleep(10)
    while True:
        try:
            resultado = await verificar_todos()
            logger.info(
                f"Check automático completado: {resultado.servicios_ok}/{resultado.total_servicios} OK "
                f"— estado={resultado.estado_global}"
            )
        except Exception:
            logger.error(f"Error en tarea de monitoreo: {traceback.format_exc()}")
        await asyncio.sleep(INTERVALO_SEGUNDOS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Iniciando servicio-monitoreo en puerto 3006")
    await init_db()
    tarea = asyncio.create_task(_tarea_monitoreo())
    logger.info(f"Tarea de monitoreo automático iniciada (cada {INTERVALO_SEGUNDOS}s)")
    yield
    tarea.cancel()
    logger.info("Cerrando servicio-monitoreo")


app = FastAPI(title="Servicio Monitoreo - Videojuegos", lifespan=lifespan)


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
    return response


app.include_router(monitoreo.router)


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/dashboard")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "servicio": "monitoreo",
        "timestamp": datetime.utcnow().isoformat(),
    }
