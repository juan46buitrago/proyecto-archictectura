import aiosqlite
import os
import logging

logger = logging.getLogger("monitoreo")

DB_PATH = os.getenv("DB_PATH", "./data/monitoreo.db")


async def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS historial (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                servicio TEXT NOT NULL,
                estado TEXT NOT NULL,
                codigo_http INTEGER,
                tiempo_ms REAL NOT NULL,
                detalle TEXT,
                checked_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()
        logger.info("Tabla historial inicializada")
