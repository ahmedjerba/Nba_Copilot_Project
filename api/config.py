"""
api / config.py
Configuration centralisée via .env et logging structuré.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

DB_URL: str = os.getenv("DB_URL") or (
    f"postgresql://{os.getenv('POSTGRES_USER', 'nba_user')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'nba_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'nba_copilot')}"
)

DEFAULT_SAISON: str = os.getenv("DEFAULT_SAISON", "2025-26")
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("nba_copilot.api")

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(DB_URL, pool_pre_ping=True)
    return _engine
