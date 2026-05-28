import logging
import os
import time
from datetime import datetime

import aiosqlite
import httpx
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from database import DB_PATH
from models import ServicioStatus, StatusGeneral

logger = logging.getLogger("monitoreo")
router = APIRouter()

SERVICIOS = {
    "api-gateway":          os.getenv("GATEWAY_URL",       "http://api-gateway:3000/health"),
    "catalogo":             os.getenv("CATALOGO_URL",      "http://servicio-catalogo:3001/health"),
    "inventario":           os.getenv("INVENTARIO_URL",    "http://servicio-inventario:3002/health"),
    "ordenes":              os.getenv("ORDENES_URL",       "http://servicio-ordenes:3003/health"),
    "pagos":                os.getenv("PAGOS_URL",         "http://servicio-pagos:3004/health"),
    "notificaciones":       os.getenv("NOTIFICACIONES_URL","http://servicio-notificaciones:3005/health"),
}

TIMEOUT = 5.0


async def _ping_servicio(nombre: str, url: str) -> ServicioStatus:
    ts = datetime.utcnow().isoformat()
    inicio = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.get(url)
        elapsed = round((time.monotonic() - inicio) * 1000, 2)
        estado = "ok" if resp.status_code == 200 else "error"
        logger.info(f"[{nombre}] {estado.upper()} {resp.status_code} {elapsed}ms")
        return ServicioStatus(
            nombre=nombre, url=url, estado=estado,
            codigo_http=resp.status_code, tiempo_ms=elapsed, timestamp=ts
        )
    except httpx.TimeoutException:
        elapsed = round((time.monotonic() - inicio) * 1000, 2)
        logger.warning(f"[{nombre}] TIMEOUT {elapsed}ms")
        return ServicioStatus(
            nombre=nombre, url=url, estado="timeout",
            tiempo_ms=elapsed, timestamp=ts, detalle="Timeout superado"
        )
    except Exception as exc:
        elapsed = round((time.monotonic() - inicio) * 1000, 2)
        logger.error(f"[{nombre}] ERROR {exc}")
        return ServicioStatus(
            nombre=nombre, url=url, estado="error",
            tiempo_ms=elapsed, timestamp=ts, detalle=str(exc)
        )


async def _guardar_historial(resultados: list[ServicioStatus]):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            "INSERT INTO historial (servicio, estado, codigo_http, tiempo_ms, detalle) VALUES (?,?,?,?,?)",
            [(r.nombre, r.estado, r.codigo_http, r.tiempo_ms, r.detalle) for r in resultados],
        )
        await db.commit()


async def verificar_todos() -> StatusGeneral:
    resultados = []
    for nombre, url in SERVICIOS.items():
        resultado = await _ping_servicio(nombre, url)
        resultados.append(resultado)

    await _guardar_historial(resultados)

    ok_count = sum(1 for r in resultados if r.estado == "ok")
    err_count = len(resultados) - ok_count

    if err_count == 0:
        global_estado = "ok"
    elif ok_count == 0:
        global_estado = "critico"
    else:
        global_estado = "degradado"

    return StatusGeneral(
        estado_global=global_estado,
        total_servicios=len(resultados),
        servicios_ok=ok_count,
        servicios_error=err_count,
        servicios=resultados,
        timestamp=datetime.utcnow().isoformat(),
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/monitoreo/status", response_model=StatusGeneral)
async def status():
    logger.info("Verificando estado de todos los servicios")
    return await verificar_todos()


@router.get("/monitoreo/historial")
async def historial(limite: int = 100):
    logger.info(f"Consultando historial últimos {limite} registros")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM historial ORDER BY id DESC LIMIT ?", (limite,)
        )
        rows = await cursor.fetchall()
    return [dict(r) for r in rows]


@router.get("/monitoreo/historial/{servicio}")
async def historial_servicio(servicio: str, limite: int = 50):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM historial WHERE servicio=? ORDER BY id DESC LIMIT ?",
            (servicio, limite),
        )
        rows = await cursor.fetchall()
    return [dict(r) for r in rows]


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    return HTMLResponse(content=_html_dashboard())


def _html_dashboard() -> str:
    servicios_js = str(list(SERVICIOS.keys()))
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Monitor — Almacén de Videojuegos</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

    body {{
      font-family: 'Segoe UI', system-ui, sans-serif;
      background: #0f1117;
      color: #e2e8f0;
      min-height: 100vh;
      padding: 2rem;
    }}

    header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 2rem;
      flex-wrap: wrap;
      gap: 1rem;
    }}

    header h1 {{
      font-size: 1.6rem;
      font-weight: 700;
      letter-spacing: -0.5px;
    }}

    header h1 span {{ color: #7c3aed; }}

    .badge-global {{
      padding: .4rem 1.1rem;
      border-radius: 99px;
      font-size: .85rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: .05em;
    }}
    .badge-ok       {{ background: #14532d; color: #4ade80; }}
    .badge-degradado{{ background: #78350f; color: #fbbf24; }}
    .badge-critico  {{ background: #7f1d1d; color: #f87171; }}
    .badge-unknown  {{ background: #1e293b; color: #94a3b8; }}

    .meta {{
      font-size: .78rem;
      color: #64748b;
      margin-bottom: 2rem;
    }}

    .meta strong {{ color: #94a3b8; }}

    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
      gap: 1.2rem;
      margin-bottom: 2.5rem;
    }}

    .card {{
      background: #1e2130;
      border: 1px solid #2d3148;
      border-radius: 14px;
      padding: 1.4rem 1.5rem;
      transition: transform .15s, border-color .15s;
      position: relative;
      overflow: hidden;
    }}

    .card::before {{
      content: '';
      position: absolute;
      top: 0; left: 0; right: 0;
      height: 3px;
      border-radius: 14px 14px 0 0;
    }}
    .card.ok::before     {{ background: #22c55e; }}
    .card.error::before  {{ background: #ef4444; }}
    .card.timeout::before{{ background: #f59e0b; }}
    .card.unknown::before{{ background: #475569; }}

    .card:hover {{ transform: translateY(-2px); border-color: #4a4f6a; }}

    .card-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: .9rem;
    }}

    .card-name {{
      font-size: 1rem;
      font-weight: 600;
      text-transform: capitalize;
    }}

    .dot {{
      width: 10px; height: 10px;
      border-radius: 50%;
      flex-shrink: 0;
    }}
    .dot.ok      {{ background: #22c55e; box-shadow: 0 0 6px #22c55e88; }}
    .dot.error   {{ background: #ef4444; box-shadow: 0 0 6px #ef444488; }}
    .dot.timeout {{ background: #f59e0b; box-shadow: 0 0 6px #f59e0b88; }}
    .dot.unknown {{ background: #475569; }}

    .card-stat {{
      display: flex;
      justify-content: space-between;
      font-size: .82rem;
      color: #94a3b8;
      margin-top: .35rem;
    }}

    .card-stat span:last-child {{ color: #cbd5e1; font-variant-numeric: tabular-nums; }}

    .card-url {{
      font-size: .72rem;
      color: #475569;
      margin-top: .7rem;
      word-break: break-all;
    }}

    .section-title {{
      font-size: 1rem;
      font-weight: 600;
      color: #94a3b8;
      margin-bottom: 1rem;
      text-transform: uppercase;
      letter-spacing: .08em;
      font-size: .78rem;
    }}

    .historial-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: .82rem;
      background: #1e2130;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid #2d3148;
    }}

    .historial-table th {{
      background: #161824;
      color: #64748b;
      text-align: left;
      padding: .6rem 1rem;
      font-weight: 500;
      text-transform: uppercase;
      font-size: .72rem;
      letter-spacing: .06em;
    }}

    .historial-table td {{
      padding: .55rem 1rem;
      border-top: 1px solid #252840;
      color: #cbd5e1;
    }}

    .historial-table tr:hover td {{ background: #252840; }}

    .pill {{
      display: inline-block;
      padding: .15rem .6rem;
      border-radius: 99px;
      font-size: .72rem;
      font-weight: 600;
    }}
    .pill.ok      {{ background: #14532d55; color: #4ade80; }}
    .pill.error   {{ background: #7f1d1d55; color: #f87171; }}
    .pill.timeout {{ background: #78350f55; color: #fbbf24; }}

    .refresh-btn {{
      background: #7c3aed;
      color: #fff;
      border: none;
      padding: .45rem 1.1rem;
      border-radius: 8px;
      cursor: pointer;
      font-size: .85rem;
      font-weight: 600;
      transition: background .15s;
    }}
    .refresh-btn:hover {{ background: #6d28d9; }}

    .countdown {{
      font-size: .75rem;
      color: #475569;
      margin-top: .3rem;
      text-align: right;
    }}

    .summary-bar {{
      display: flex;
      gap: 1.5rem;
      margin-bottom: 2rem;
      flex-wrap: wrap;
    }}

    .summary-item {{
      background: #1e2130;
      border: 1px solid #2d3148;
      border-radius: 10px;
      padding: .7rem 1.4rem;
      text-align: center;
    }}

    .summary-item .num {{
      font-size: 1.8rem;
      font-weight: 700;
      line-height: 1;
    }}
    .summary-item .lbl {{ font-size: .72rem; color: #64748b; margin-top: .2rem; }}
    .num.ok-num  {{ color: #22c55e; }}
    .num.err-num {{ color: #ef4444; }}
    .num.tot-num {{ color: #7c3aed; }}

    #loading {{
      text-align: center;
      padding: 3rem;
      color: #475569;
      font-size: .9rem;
    }}
  </style>
</head>
<body>

<header>
  <h1>🎮 Monitor <span>Microservicios</span></h1>
  <div style="display:flex;flex-direction:column;align-items:flex-end;gap:.3rem">
    <button class="refresh-btn" onclick="cargar()">↻ Actualizar</button>
    <div class="countdown" id="countdown">Próxima actualización en 30s</div>
  </div>
</header>

<div id="loading">Cargando estado de los servicios...</div>

<div id="contenido" style="display:none">
  <div class="summary-bar">
    <div class="summary-item">
      <div class="num tot-num" id="total">—</div>
      <div class="lbl">SERVICIOS</div>
    </div>
    <div class="summary-item">
      <div class="num ok-num" id="ok-count">—</div>
      <div class="lbl">EN LÍNEA</div>
    </div>
    <div class="summary-item">
      <div class="num err-num" id="err-count">—</div>
      <div class="lbl">CON ERROR</div>
    </div>
    <div class="summary-item" style="margin-left:auto">
      <div id="badge-global" class="badge-global badge-unknown">—</div>
      <div class="lbl" style="margin-top:.5rem">ESTADO GLOBAL</div>
    </div>
  </div>

  <div class="meta">
    Última verificación: <strong id="ultima-vez">—</strong>
  </div>

  <div class="grid" id="grid-servicios"></div>

  <div class="section-title">Historial reciente</div>
  <table class="historial-table">
    <thead>
      <tr>
        <th>#</th>
        <th>Servicio</th>
        <th>Estado</th>
        <th>HTTP</th>
        <th>Tiempo (ms)</th>
        <th>Fecha</th>
      </tr>
    </thead>
    <tbody id="tbody-historial"></tbody>
  </table>
</div>

<script>
  let timerInterval = null;
  let segundos = 30;

  function estadoClase(e) {{
    if (e === 'ok') return 'ok';
    if (e === 'timeout') return 'timeout';
    return 'error';
  }}

  function renderCard(s) {{
    const cls = estadoClase(s.estado);
    const ms = s.tiempo_ms != null ? s.tiempo_ms.toFixed(1) + ' ms' : '—';
    return `
      <div class="card ${{cls}}">
        <div class="card-header">
          <span class="card-name">${{s.nombre}}</span>
          <span class="dot ${{cls}}"></span>
        </div>
        <div class="card-stat">
          <span>Estado</span>
          <span>${{s.estado.toUpperCase()}}</span>
        </div>
        <div class="card-stat">
          <span>HTTP</span>
          <span>${{s.codigo_http ?? '—'}}</span>
        </div>
        <div class="card-stat">
          <span>Respuesta</span>
          <span>${{ms}}</span>
        </div>
        ${{s.detalle ? `<div class="card-stat"><span>Detalle</span><span style="color:#f87171">${{s.detalle}}</span></div>` : ''}}
        <div class="card-url">${{s.url}}</div>
      </div>`;
  }}

  function renderHistorial(rows) {{
    return rows.map(r => `
      <tr>
        <td style="color:#475569">${{r.id}}</td>
        <td>${{r.servicio}}</td>
        <td><span class="pill ${{estadoClase(r.estado)}}">${{r.estado}}</span></td>
        <td>${{r.codigo_http ?? '—'}}</td>
        <td>${{r.tiempo_ms.toFixed(1)}}</td>
        <td style="color:#64748b">${{r.checked_at}}</td>
      </tr>`).join('');
  }}

  async function cargar() {{
    try {{
      const [statusRes, histRes] = await Promise.all([
        fetch('/monitoreo/status'),
        fetch('/monitoreo/historial?limite=30')
      ]);
      const data  = await statusRes.json();
      const histo = await histRes.json();

      document.getElementById('loading').style.display = 'none';
      document.getElementById('contenido').style.display = 'block';

      document.getElementById('total').textContent     = data.total_servicios;
      document.getElementById('ok-count').textContent  = data.servicios_ok;
      document.getElementById('err-count').textContent = data.servicios_error;
      document.getElementById('ultima-vez').textContent = new Date(data.timestamp + 'Z').toLocaleString('es-MX');

      const badge = document.getElementById('badge-global');
      badge.textContent  = data.estado_global.toUpperCase();
      badge.className    = 'badge-global badge-' + data.estado_global;

      document.getElementById('grid-servicios').innerHTML =
        data.servicios.map(renderCard).join('');

      document.getElementById('tbody-historial').innerHTML =
        histo.length ? renderHistorial(histo) : '<tr><td colspan="6" style="text-align:center;color:#475569;padding:1.5rem">Sin registros aún</td></tr>';

      reiniciarContador();
    }} catch(e) {{
      console.error('Error al cargar estado:', e);
    }}
  }}

  function reiniciarContador() {{
    clearInterval(timerInterval);
    segundos = 30;
    document.getElementById('countdown').textContent = `Próxima actualización en ${{segundos}}s`;
    timerInterval = setInterval(() => {{
      segundos--;
      document.getElementById('countdown').textContent = `Próxima actualización en ${{segundos}}s`;
      if (segundos <= 0) cargar();
    }}, 1000);
  }}

  cargar();
</script>
</body>
</html>"""
