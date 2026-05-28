import os
import uuid
import logging
from datetime import datetime

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

logger = logging.getLogger("api-gateway")
router = APIRouter()

CATALOGO_URL = os.getenv("CATALOGO_URL", "http://servicio-catalogo:3001")
INVENTARIO_URL = os.getenv("INVENTARIO_URL", "http://servicio-inventario:3002")
ORDENES_URL = os.getenv("ORDENES_URL", "http://servicio-ordenes:3003")
PAGOS_URL = os.getenv("PAGOS_URL", "http://servicio-pagos:3004")
NOTIFICACIONES_URL = os.getenv("NOTIFICACIONES_URL", "http://servicio-notificaciones:3005")

TIMEOUT = 5.0


def _gateway_headers() -> dict:
    return {
        "X-Gateway": "true",
        "X-Request-ID": str(uuid.uuid4()),
    }


async def proxy_request(method: str, url: str, request: Request) -> Response:
    headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}
    headers.update(_gateway_headers())

    logger.info(f"Proxy [{method}] → {url}  request-id={headers['X-Request-ID']}")

    try:
        body = await request.body() if method in ("POST", "PUT", "PATCH") else None
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.request(
                method=method,
                url=url,
                headers=headers,
                content=body,
                params=dict(request.query_params),
            )
        logger.info(f"Proxy [{method}] ← {url}  status={resp.status_code}")
        return Response(
            content=resp.content,
            status_code=resp.status_code,
            media_type=resp.headers.get("content-type", "application/json"),
        )
    except httpx.TimeoutException:
        logger.error(f"Timeout al llamar [{method}] {url}")
        return JSONResponse(
            status_code=503,
            content={
                "error": f"El servicio no respondió en {TIMEOUT} segundos",
                "codigo": "SERVICIO_TIMEOUT",
            },
        )
    except Exception as exc:
        logger.error(f"Error al llamar [{method}] {url}: {exc}")
        return JSONResponse(
            status_code=503,
            content={"error": "Servicio interno no disponible", "codigo": "SERVICIO_NO_DISPONIBLE"},
        )


# ── Catálogo ──────────────────────────────────────────────────────────────────

@router.get("/api/catalogo/juegos")
async def get_juegos(request: Request):
    return await proxy_request("GET", f"{CATALOGO_URL}/juegos", request)


@router.get("/api/catalogo/juegos/{juego_id}")
async def get_juego(juego_id: int, request: Request):
    return await proxy_request("GET", f"{CATALOGO_URL}/juegos/{juego_id}", request)


@router.post("/api/catalogo/juegos")
async def crear_juego(request: Request):
    return await proxy_request("POST", f"{CATALOGO_URL}/juegos", request)


# ── Inventario ────────────────────────────────────────────────────────────────

@router.get("/api/inventario")
async def get_inventario(request: Request):
    return await proxy_request("GET", f"{INVENTARIO_URL}/inventario", request)


@router.get("/api/inventario/{juego_id}")
async def get_inventario_juego(juego_id: int, request: Request):
    return await proxy_request("GET", f"{INVENTARIO_URL}/inventario/{juego_id}", request)


# ── Órdenes ───────────────────────────────────────────────────────────────────

@router.post("/api/ordenes")
async def crear_orden(request: Request):
    return await proxy_request("POST", f"{ORDENES_URL}/ordenes", request)


@router.get("/api/ordenes")
async def get_ordenes(request: Request):
    return await proxy_request("GET", f"{ORDENES_URL}/ordenes", request)


@router.get("/api/ordenes/{orden_id}")
async def get_orden(orden_id: int, request: Request):
    return await proxy_request("GET", f"{ORDENES_URL}/ordenes/{orden_id}", request)


# ── Pagos ─────────────────────────────────────────────────────────────────────

@router.post("/api/pagos/procesar")
async def procesar_pago(request: Request):
    return await proxy_request("POST", f"{PAGOS_URL}/pagos/procesar", request)


# ── Notificaciones ────────────────────────────────────────────────────────────

@router.get("/api/notificaciones")
async def get_notificaciones(request: Request):
    return await proxy_request("GET", f"{NOTIFICACIONES_URL}/notificaciones", request)


# ── Health global ─────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    servicios_urls = {
        "catalogo": f"{CATALOGO_URL}/health",
        "inventario": f"{INVENTARIO_URL}/health",
        "ordenes": f"{ORDENES_URL}/health",
        "pagos": f"{PAGOS_URL}/health",
        "notificaciones": f"{NOTIFICACIONES_URL}/health",
    }

    resultados = {}
    all_ok = True

    async with httpx.AsyncClient(timeout=3.0) as client:
        for nombre, url in servicios_urls.items():
            try:
                resp = await client.get(url)
                ok = resp.status_code == 200
                resultados[nombre] = {"status": "ok" if ok else "error", "code": resp.status_code}
                if not ok:
                    all_ok = False
            except Exception as exc:
                resultados[nombre] = {"status": "error", "error": str(exc)}
                all_ok = False

    return {
        "status": "ok" if all_ok else "degradado",
        "servicio": "api-gateway",
        "servicios": resultados,
        "timestamp": datetime.utcnow().isoformat(),
    }
