import aiosqlite
import os
import logging

logger = logging.getLogger("ordenes")

DB_PATH = os.getenv("DB_PATH", "./data/ordenes.db")


async def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ordenes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                juego_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL,
                total REAL NOT NULL,
                estado TEXT NOT NULL DEFAULT 'pendiente',
                cliente_id TEXT NOT NULL,
                canal TEXT NOT NULL,
                metodo_pago TEXT NOT NULL,
                error_detalle TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()
        logger.info("Tabla ordenes inicializada")
