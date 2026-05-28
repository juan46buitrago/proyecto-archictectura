import logging

import aiosqlite
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from database import DB_PATH
from models import JuegoCreate, JuegoResponse

logger = logging.getLogger("catalogo")
router = APIRouter()


def _row_to_dict(row: aiosqlite.Row) -> dict:
    d = dict(row)
    d["disponible"] = bool(d["disponible"])
    return d


@router.get("/juegos", response_model=list[JuegoResponse])
async def listar_juegos():
    logger.info("Listando todos los juegos")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM juegos ORDER BY id")
        rows = await cursor.fetchall()
    return [_row_to_dict(r) for r in rows]


@router.get("/juegos/{juego_id}", response_model=JuegoResponse)
async def obtener_juego(juego_id: int):
    logger.info(f"Consultando juego id={juego_id}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM juegos WHERE id = ?", (juego_id,))
        row = await cursor.fetchone()

    if row is None:
        logger.warning(f"Juego id={juego_id} no encontrado")
        raise HTTPException(
            status_code=404,
            detail={"error": f"Juego con id {juego_id} no encontrado", "codigo": "JUEGO_NO_ENCONTRADO"},
        )
    return _row_to_dict(row)


@router.post("/juegos", response_model=JuegoResponse, status_code=201)
async def crear_juego(juego: JuegoCreate):
    logger.info(f"Creando juego: titulo={juego.titulo}, tipo={juego.tipo}")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "INSERT INTO juegos (titulo, consola, genero, precio, tipo) VALUES (?, ?, ?, ?, ?)",
            (juego.titulo, juego.consola, juego.genero, juego.precio, juego.tipo),
        )
        await db.commit()
        new_id = cursor.lastrowid
        cursor2 = await db.execute("SELECT * FROM juegos WHERE id = ?", (new_id,))
        row = await cursor2.fetchone()

    logger.info(f"Juego creado id={new_id}")
    return _row_to_dict(row)
