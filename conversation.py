import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from config.settings import BASE_DIR

DEFAULT_PATH = BASE_DIR / "data" / "conversations.sqlite3"
LEGACY_PATH = BASE_DIR / "data" / "conversations.json"


@dataclass
class Conversation:
    summary: str = ""
    history: list[dict[str, str]] = field(default_factory=list)
    revision: int = 0


class ConversationManager:
    def __init__(self, file_path=DEFAULT_PATH, *, legacy_path=None):
        self.path = Path(file_path)
        self.legacy_path = LEGACY_PATH if self.path == DEFAULT_PATH else legacy_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    customer_id TEXT PRIMARY KEY, summary TEXT NOT NULL,
                    history TEXT NOT NULL, revision INTEGER NOT NULL
                )
            """)

    def get(self, customer_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT summary, history, revision FROM conversations WHERE customer_id = ?",
                (customer_id,),
            ).fetchone()
        if row:
            summary, history, revision = row
            return Conversation(summary, json.loads(history), revision)
        if self.legacy_path and self.legacy_path.exists():
            data = json.loads(self.legacy_path.read_text(encoding="utf-8"))
            history = data.get(customer_id, [])
            if not isinstance(history, list) or len(history) % 2:
                raise ValueError("Invalid legacy conversation history")
            for index, message in enumerate(history):
                role = "assistant" if index % 2 else "user"
                if (not isinstance(message, dict) or message.get("role") != role
                        or not isinstance(message.get("content"), str)):
                    raise ValueError("Invalid legacy conversation message")
            return Conversation(history=history)
        return Conversation()

    def save(self, customer_id, conversation):
        with closing(sqlite3.connect(self.path)) as db, db:
            updated = db.execute("""
                INSERT INTO conversations (customer_id, summary, history, revision)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(customer_id) DO UPDATE SET
                    summary = excluded.summary, history = excluded.history,
                    revision = excluded.revision
                WHERE conversations.revision = excluded.revision - 1
            """, (customer_id, conversation.summary,
                  json.dumps(conversation.history, ensure_ascii=False), conversation.revision + 1))
            if updated.rowcount != 1:
                raise ValueError("This conversation changed in another process. Retry the message.")

    def get_history(self, customer_id):
        return self.get(customer_id).history

    def count_turns(self, customer_id):
        return len(self.get_history(customer_id)) // 2

    def clear_history(self, customer_id):
        previous = self.get(customer_id)
        self.save(customer_id, Conversation(revision=previous.revision))
