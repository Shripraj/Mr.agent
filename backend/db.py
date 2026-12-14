"""Thin persistence layer. All SQL is isolated here and uses standard parameterised
statements so swapping to PostgreSQL only requires replacing connect()/placeholders."""
import json, sqlite3, uuid, datetime as dt
from config import DATABASE_URL, STORAGE

DB_PATH = DATABASE_URL.replace("sqlite:///", "")

def connect():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS analyses(
            id TEXT PRIMARY KEY, created_at TEXT, status TEXT, original_filename TEXT,
            original_path TEXT, cleaned_path TEXT, brief TEXT, data TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT, ts TEXT, kind TEXT, message TEXT)""")

def new_analysis(aid, filename, path, brief):
    with connect() as c:
        c.execute("INSERT INTO analyses VALUES(?,?,?,?,?,?,?,?)",
                  (aid, dt.datetime.now(dt.timezone.utc).isoformat(), "uploaded", filename, str(path), None,
                   json.dumps(brief), "{}"))
    return aid

def get(aid):
    with connect() as c:
        r = c.execute("SELECT * FROM analyses WHERE id=?", (aid,)).fetchone()
    if not r: return None
    d = dict(r); d["brief"] = json.loads(d["brief"]); d["data"] = json.loads(d["data"]); return d

def update(aid, status=None, cleaned_path=None, **data_fields):
    cur = get(aid)
    merged = {**cur["data"], **data_fields}
    with connect() as c:
        c.execute("UPDATE analyses SET status=COALESCE(?,status), cleaned_path=COALESCE(?,cleaned_path), data=? WHERE id=?",
                  (status, cleaned_path, json.dumps(merged, default=str), aid))

def log(aid, kind, message):
    with connect() as c:
        c.execute("INSERT INTO events(analysis_id,ts,kind,message) VALUES(?,?,?,?)",
                  (aid, dt.datetime.now(dt.timezone.utc).isoformat(), kind, message))

def list_all():
    with connect() as c:
        rows = c.execute("SELECT id, created_at, status, original_filename, data FROM analyses ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        d = json.loads(r["data"])
        out.append({"id": r["id"], "created_at": r["created_at"], "status": r["status"], "filename": r["original_filename"],
                    "saved_name": d.get("saved_name"), "saved_at": d.get("saved_at")})
    return out
