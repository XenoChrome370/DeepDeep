"""SQLite conversation memory and lightweight user facts."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
import threading
import uuid

from config import env_flag

DEFAULT_TITLE = "New conversation"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteMemory:
    """Small, dependency-free persistence layer for DeepDeep."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            str(self.db_path), check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._connection.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    name TEXT,
                    facts TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    last_seen TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    conversation_id TEXT
                );
                """
            )
            columns = {
                row["name"]
                for row in cur.execute("PRAGMA table_info(messages)").fetchall()
            }
            if "conversation_id" not in columns:
                cur.execute("ALTER TABLE messages ADD COLUMN conversation_id TEXT")
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_conversation "
                "ON messages(conversation_id, id)"
            )
            self._connection.commit()

    # -- users -----------------------------------------------------------------
    def ensure_user(self, user_id: str, name: str | None = None) -> None:
        with self._lock:
            now = _now()
            self._connection.execute(
                """
                INSERT INTO users (user_id, name, facts, created_at, last_seen)
                VALUES (?, ?, '{}', ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET last_seen = excluded.last_seen
                """,
                (user_id, name or user_id, now, now),
            )
            self._connection.commit()

    def set_fact(self, user_id: str, key: str, value: str) -> None:
        with self._lock:
            self.ensure_user(user_id)
            row = self._connection.execute(
                "SELECT facts FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            facts: Dict[str, Any] = {}
            if row and row["facts"]:
                try:
                    loaded = json.loads(row["facts"])
                    if isinstance(loaded, dict):
                        facts = loaded
                except ValueError:
                    facts = {}
            facts[key] = value
            self._connection.execute(
                "UPDATE users SET facts = ?, last_seen = ? WHERE user_id = ?",
                (json.dumps(facts, ensure_ascii=False), _now(), user_id),
            )
            self._connection.commit()

    def facts(self, user_id: str) -> Dict[str, Any]:
        with self._lock:
            row = self._connection.execute(
                "SELECT facts FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row or not row["facts"]:
                return {}
            try:
                loaded = json.loads(row["facts"])
                return loaded if isinstance(loaded, dict) else {}
            except ValueError:
                return {}

    # -- conversations ---------------------------------------------------------
    def create_conversation(self, user_id: str, title: str = DEFAULT_TITLE) -> str:
        with self._lock:
            self.ensure_user(user_id)
            conversation_id = uuid.uuid4().hex
            now = _now()
            self._connection.execute(
                "INSERT INTO conversations "
                "(conversation_id, user_id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (conversation_id, user_id, title or DEFAULT_TITLE, now, now),
            )
            self._connection.commit()
            return conversation_id

    def list_conversations(self, user_id: str) -> List[Dict[str, str]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT conversation_id, user_id, title, created_at, updated_at "
                "FROM conversations WHERE user_id = ? "
                "ORDER BY updated_at DESC, created_at DESC",
                (user_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def conversation_belongs_to_user(self, user_id: str, conversation_id: str) -> bool:
        with self._lock:
            row = self._connection.execute(
                "SELECT 1 FROM conversations WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()
            return row is not None

    def rename_conversation(self, user_id: str, conversation_id: str, title: str) -> None:
        clean = " ".join(title.split()).strip()[:80]
        if not clean:
            clean = DEFAULT_TITLE
        with self._lock:
            self._connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? "
                "WHERE conversation_id = ? AND user_id = ?",
                (clean, _now(), conversation_id, user_id),
            )
            self._connection.commit()

    def delete_conversation(self, user_id: str, conversation_id: str) -> None:
        with self._lock:
            self._connection.execute(
                "DELETE FROM messages WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            )
            self._connection.execute(
                "DELETE FROM conversations WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            )
            self._connection.commit()

    def clear_history(self, user_id: str, conversation_id: str) -> None:
        with self._lock:
            self._connection.execute(
                "DELETE FROM messages WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            )
            self._connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? "
                "WHERE conversation_id = ? AND user_id = ?",
                (DEFAULT_TITLE, _now(), conversation_id, user_id),
            )
            self._connection.commit()

    # -- messages --------------------------------------------------------------
    def add_message(
        self, user_id: str, conversation_id: str, role: str, content: str
    ) -> None:
        if role not in {"user", "assistant"}:
            raise ValueError("role must be 'user' or 'assistant'")
        with self._lock:
            now = _now()
            self._connection.execute(
                "INSERT INTO messages (user_id, role, content, timestamp, conversation_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, role, content, now, conversation_id),
            )
            row = self._connection.execute(
                "SELECT title FROM conversations WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()
            if row is not None:
                title = row["title"]
                if (
                    role == "user"
                    and title == DEFAULT_TITLE
                    and env_flag("DEEPDEEP_AUTO_RENAME_CHATS", True)
                ):
                    title = self._title_from_message(content) or DEFAULT_TITLE
                self._connection.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? "
                    "WHERE conversation_id = ? AND user_id = ?",
                    (title, now, conversation_id, user_id),
                )
            self._connection.commit()

    @staticmethod
    def _title_from_message(message: str) -> str:
        text = " ".join(message.split())
        for prefix in ("/web ", "/web"):
            if text.startswith(prefix):
                text = text[len(prefix) :].strip()
                break
        if not text or text.startswith("/"):
            return DEFAULT_TITLE
        return text[:48] + ("…" if len(text) > 48 else "")

    def conversation_messages(
        self, conversation_id: str, limit: int = 1000
    ) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, role, content, timestamp FROM messages "
                "WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
            items = [dict(row) for row in rows]
            items.reverse()
            return items

    def close(self) -> None:
        with self._lock:
            try:
                self._connection.close()
            except sqlite3.Error:
                pass
