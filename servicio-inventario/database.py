import aiosqlite
import os
import logging

logger = logging.getLogger("inventario")

DB_PATH = os.getenv("DB_PATH", "./data/inventario.db")


async def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                juego_id INTEGER NOT NULL UNIQUE,
                sede TEXT NOT NULL DEFAULT 'principal',
                stock_fisico INTEGER NOT NULL DEFAULT 0,
                stock_virtual INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()

        cursor = await db.execute("SELECT COUNT(*) FROM inventario")
        count = (await cursor.fetchone())[0]

        if count == 0:
            seed_data = [
                (1, "principal", 15, 0),
                (2, "principal", 8, 0),
                (3, "principal", 0, 999),
                (4, "principal", 20, 0),
                (5, "principal", 0, 999),
            ]
            await db.executemany(
                "INSERT INTO inventario (juego_id, sede, stock_fisico, stock_virtual) VALUES (?, ?, ?, ?)",
                seed_data,
            )
            await db.commit()
            logger.info(f"Seed completado: {len(seed_data)} registros de inventario insertados")
        else:
            logger.info(f"Base de datos ya tiene {count} registros de inventario, omitiendo seed")
