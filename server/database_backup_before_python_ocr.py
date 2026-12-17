
import os
from pathlib import Path
from threading import RLock

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

# Load the .env file from the server folder
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

_engine: Engine | None = None
_engine_url: str | None = None
_engine_lock = RLock()


def get_engine() -> Engine:
    global _engine, _engine_url

    url = os.environ.get("DATABASE_URL", "").strip()

    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured in server/.env"
        )

    if url.startswith("sqlite:") and os.environ.get("APP_ENV") != "test":
        raise RuntimeError("SQLite is restricted to tests")

    if not url.startswith(("mysql+pymysql://", "sqlite:")):
        raise RuntimeError("DATABASE_URL must use mysql+pymysql://")

    with _engine_lock:
        if _engine is None or _engine_url != url:
            if _engine is not None:
                _engine.dispose()

            _engine = create_engine(url, pool_pre_ping=True)
            _engine_url = url

        return _engine


def new_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def reset_engine():
    global _engine, _engine_url

    with _engine_lock:
        if _engine is not None:
            _engine.dispose()

        _engine = None
        _engine_url = None
