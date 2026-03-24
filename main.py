import json
import uuid
from pathlib import Path
from typing import List

import aiosqlite
from fastapi import FastAPI, Depends, Form, UploadFile, File, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager

from database import init_db, get_db

BASE_DIR   = Path(__file__).resolve().parent
DATA_DIR   = BASE_DIR / "data"
IMAGES_DIR = BASE_DIR / "static" / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

# ── static data ───────────────────────────────────────────────────────────────
with open(DATA_DIR / "entries.json", encoding="utf-8") as f:
    ENTRIES: List[dict] = json.load(f)

ENTRIES_BY_ID: dict = {e["id"]: e for e in ENTRIES}

with open(DATA_DIR / "logo_map.json") as f:
    _logo = json.load(f)
ROW_HASH:  dict = {int(k): v for k, v in _logo["row_hash"].items()}
HASH_FILE: dict = _logo["hash_file"]

# col2 article images
_col2_path = DATA_DIR / "col2_map.json"
COL2_MAP: dict = {}
if _col2_path.exists():
    with open(_col2_path) as f:
        COL2_MAP = {int(k): v for k, v in json.load(f).items()}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ── helpers ───────────────────────────────────────────────────────────────────
async def get_all_states(db) -> dict:
    async with db.execute(
        "SELECT id, done, bookmarked, newspaper, image_path, notes FROM entries"
    ) as cur:
        rows = await cur.fetchall()
    return {r["id"]: dict(r) for r in rows}


async def get_logo_names(db) -> dict:
    async with db.execute("SELECT hash, name FROM logo_names") as cur:
        rows = await cur.fetchall()
    return {r["hash"]: r["name"] for r in rows}


async def upsert_entry(db, eid: int, **kwargs):
    async with db.execute("SELECT id FROM entries WHERE id=?", (eid,)) as cur:
        row = await cur.fetchone()
    if row:
        sets = ", ".join(f"{k}=?" for k in kwargs)
        vals = list(kwargs.values()) + [eid]
        await db.execute(
            f"UPDATE entries SET {sets}, updated_at=datetime('now') WHERE id=?", vals
        )
    else:
        kwargs["id"] = eid
        cols         = ", ".join(kwargs.keys())
        placeholders = ", ".join("?" for _ in kwargs)
        await db.execute(
            f"INSERT INTO entries ({cols}) VALUES ({placeholders})",
            list(kwargs.values()),
        )
    await db.commit()


# ── routes ────────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def index(request: Request, db=Depends(get_db)):
    states     = await get_all_states(db)
    total      = len(ENTRIES)
    done       = sum(1 for s in states.values() if s["done"])
    bookmarked = sum(1 for s in states.values() if s["bookmarked"])
    pct        = round(done / total * 100, 1) if total else 0
    return templates.TemplateResponse("index.html", {
        "request": request, "total": total, "done": done,
        "bookmarked": bookmarked, "remaining": total - done, "pct": pct,
    })


@app.get("/api/entries")
async def list_entries(
    tab:      str = Query("all"),
    search:   str = Query(""),
    page:     int = Query(1),
    per_page: int = Query(20),
    db=Depends(get_db),
):
    states     = await get_all_states(db)
    logo_names = await get_logo_names(db)

    entries = list(ENTRIES)

    if search.strip():
        q = search.strip().lower()
        entries = [
            e for e in entries
            if q in (e["subject"] + e["article_title"] + e["writer"]
                     + e["date"] + e["pub_raw"] + " ".join(e["content"])).lower()
        ]

    if tab == "pending":
        entries = [e for e in entries if not states.get(e["id"], {}).get("done")]
    elif tab == "done":
        entries = [e for e in entries if     states.get(e["id"], {}).get("done")]
    elif tab == "bookmarked":
        entries = [e for e in entries if     states.get(e["id"], {}).get("bookmarked")]

    total = len(entries)
    start = (page - 1) * per_page
    page_entries = entries[start: start + per_page]

    result = []
    for e in page_entries:
        s         = states.get(e["id"], {})
        h         = ROW_HASH.get(e["id"])
        logo_file = HASH_FILE.get(h) if h else None
        newspaper = s.get("newspaper") or (logo_names.get(h, "") if h else "")
        col2_img  = COL2_MAP.get(e["id"])

        result.append({
            **e,
            "done":       bool(s.get("done")),
            "bookmarked": bool(s.get("bookmarked")),
            "newspaper":  newspaper,
            "image_path": s.get("image_path", ""),
            "notes":      s.get("notes", ""),
            "logo_file":  logo_file,   # newspaper logo (col1) - can be None
            "logo_hash":  h,
            "col2_img":   col2_img,    # article image (col2) - can be None
        })

    return {"entries": result, "total": total, "page": page, "per_page": per_page}


@app.post("/api/entry/{eid}/done")
async def toggle_done(eid: int, db=Depends(get_db)):
    async with db.execute("SELECT done FROM entries WHERE id=?", (eid,)) as cur:
        row = await cur.fetchone()
    current = row["done"] if row else 0
    await upsert_entry(db, eid, done=0 if current else 1)
    return {"done": not bool(current)}


@app.post("/api/entry/{eid}/bookmark")
async def toggle_bookmark(eid: int, db=Depends(get_db)):
    async with db.execute("SELECT bookmarked FROM entries WHERE id=?", (eid,)) as cur:
        row = await cur.fetchone()
    current = row["bookmarked"] if row else 0
    await upsert_entry(db, eid, bookmarked=0 if current else 1)
    return {"bookmarked": not bool(current)}


@app.post("/api/entry/{eid}/newspaper")
async def set_newspaper(eid: int, name: str = Form(...), db=Depends(get_db)):
    await upsert_entry(db, eid, newspaper=name)
    return {"ok": True}


@app.post("/api/logo/{logo_hash}/name")
async def set_logo_name(logo_hash: str, name: str = Form(...), db=Depends(get_db)):
    """Save newspaper name for all entries sharing this logo hash."""
    await db.execute(
        "INSERT INTO logo_names (hash, name) VALUES (?,?)"
        " ON CONFLICT(hash) DO UPDATE SET name=?",
        (logo_hash, name, name),
    )
    await db.commit()
    return {"ok": True}


@app.post("/api/entry/{eid}/image")
async def upload_image(eid: int, file: UploadFile = File(...), db=Depends(get_db)):
    ext      = Path(file.filename).suffix.lower() or ".jpg"
    filename = f"entry_{eid}_{uuid.uuid4().hex[:8]}{ext}"
    dest     = IMAGES_DIR / filename

    async with db.execute("SELECT image_path FROM entries WHERE id=?", (eid,)) as cur:
        row = await cur.fetchone()
    if row and row["image_path"]:
        old = IMAGES_DIR / row["image_path"]
        if old.exists():
            old.unlink()

    dest.write_bytes(await file.read())
    await upsert_entry(db, eid, image_path=filename)
    return {"image_path": filename}


@app.delete("/api/entry/{eid}/image")
async def delete_image(eid: int, db=Depends(get_db)):
    async with db.execute("SELECT image_path FROM entries WHERE id=?", (eid,)) as cur:
        row = await cur.fetchone()
    if row and row["image_path"]:
        old = IMAGES_DIR / row["image_path"]
        if old.exists():
            old.unlink()
    await upsert_entry(db, eid, image_path="")
    return {"ok": True}


@app.get("/api/stats")
async def stats(db=Depends(get_db)):
    states     = await get_all_states(db)
    done       = sum(1 for s in states.values() if s["done"])
    bookmarked = sum(1 for s in states.values() if s["bookmarked"])
    total      = len(ENTRIES)
    return {"total": total, "done": done, "bookmarked": bookmarked, "remaining": total - done}
