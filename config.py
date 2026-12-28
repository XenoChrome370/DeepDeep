"""Paths and environment settings for DeepDeep.

Everything lives next to the code by default so the project works from a USB
stick or any extracted folder without touching the rest of the system.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DEEPDEEP_DATA_DIR", BASE_DIR / "data"))
DB_PATH = DATA_DIR / "deepdeep.db"
DOCS_DIR = DATA_DIR / "docs"
INDEX_PATH = DATA_DIR / "index.json"

MODEL_ID = os.getenv("DEEPDEEP_MODEL", "Qwen/Qwen2.5-1.5B-Instruct")

HOST = os.getenv("DEEPDEEP_HOST", "127.0.0.1")
PORT = int(os.getenv("DEEPDEEP_PORT", "5000"))

MAX_NEW_TOKENS = int(os.getenv("DEEPDEEP_MAX_NEW_TOKENS", "512"))
HISTORY_MESSAGES = int(os.getenv("DEEPDEEP_HISTORY_MESSAGES", "8"))


def env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
