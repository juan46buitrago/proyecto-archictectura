import aiosqlite
import os
import logging

logger = logging.getLogger("catalogo")

DB_PATH = os.getenv("DB_PATH", "./data/catalogo.db")


async def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS juegos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                consola TEXT NOT NULL,
                genero TEXT NOT NULL,
                precio REAL NOT NULL,
                tipo TEXT NOT NULL,
                disponible INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.commit()

        cursor = await db.execute("SELECT COUNT(*) FROM juegos")
        count = (await cursor.fetchone())[0]

        if count == 0:
            seed_data = [
                ("God of War Ragnarök", "PS5", "Acción", 69.99, "fisico"),
                ("Zelda Tears of the Kingdom", "Nintendo Switch", "Aventura", 59.99, "fisico"),
                ("Minecraft", "PC", "Sandbox", 26.99, "digital"),
                ("FIFA 25", "PS5", "Deportes", 69.99, "fisico"),
                ("Hollow Knight", "PC", "Metroidvania", 14.99, "digital"),
            ]
            await db.executemany(
                "INSERT INTO juegos (titulo, consola, genero, precio, tipo) VALUES (?, ?, ?, ?, ?)",
                seed_data,
            )
            await db.commit()
            logger.info(f"Seed completado: {len(seed_data)} juegos insertados")
        else:
            logger.info(f"Base de datos ya tiene {count} juegos, omitiendo seed")
