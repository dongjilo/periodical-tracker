import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "tracker.db"


async def get_db():
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        yield db


async def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS entries (
                id          INTEGER PRIMARY KEY,
                done        INTEGER NOT NULL DEFAULT 0,
                bookmarked  INTEGER NOT NULL DEFAULT 0,
                newspaper   TEXT    NOT NULL DEFAULT '',
                image_path  TEXT    NOT NULL DEFAULT '',
                notes       TEXT    NOT NULL DEFAULT '',
                updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS logo_names (
                hash        TEXT PRIMARY KEY,
                name        TEXT NOT NULL DEFAULT ''
            )
        """)
        await db.commit()
