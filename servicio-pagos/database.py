import aiosqlite
import os
import logging

logger = logging.getLogger("pagos")

DB_PATH = os.getenv("DB_PATH", "./data/pagos.db")


async def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pagos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaccion_id TEXT NOT NULL UNIQUE,
                orden_id TEXT NOT NULL,
                monto REAL NOT NULL,
                metodo_pago TEXT NOT NULL,
                estado TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()
        logger.info("Tabla pagos inicializada")
