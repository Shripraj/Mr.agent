import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
BASE = Path(__file__).parent
STORAGE = Path(os.getenv("STORAGE_DIR", BASE / "storage"))
# SQLAlchemy-style URL is reserved for a PostgreSQL migration; MVP uses sqlite3 via db.py
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{STORAGE / 'app.db'}")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))
ALLOWED_EXT = {".csv", ".xlsx", ".xls"}
STORAGE.mkdir(parents=True, exist_ok=True)
