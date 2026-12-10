import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from utils.json_store import locked, read_object, write_object
from config.settings import BASE_DIR

DEFAULT_PATH = BASE_DIR / "data" / "conversations.json"


@dataclass
class Conversation:
    summary: str = ""
    history: list[dict[str, str]] = field(default_factory=list)
    revision: int = 0


class ConversationManager:
    def __init__(self, file_path=DEFAULT_PATH, *, legacy_path=None):
        self.path = Path(file_path)
        with locked(self.path):
            records = read_object(self.path)
            legacy_db = self.path.with_suffix(".sqlite3")
            if legacy_db.exists():
                with closing(sqlite3.connect(legacy_db)) as db:
                    rows = db.execute("SELECT customer_id, summary, history, revision FROM conversations")
                    for customer, summary, history, revision in rows:
                        previous = records.get(customer)
                        if previous is None or isinstance(previous, list):
                            records[customer] = dict(summary=summary, history=json.loads(history), revision=revision)
            if legacy_path and Path(legacy_path).exists():
                for customer, history in read_object(Path(legacy_path)).items():
                    records.setdefault(customer, history)
            if not self.path.exists() or records != read_object(self.path):
                write_object(self.path, records)

    def get(self, customer_id):
        record = read_object(self.path).get(customer_id, {})
        if isinstance(record, list):
            return Conversation(history=record)
        return Conversation(**record)

    def save(self, customer_id, conversation):
        with locked(self.path):
            records = read_object(self.path)
            current = records.get(customer_id, {})
            revision = current.get("revision", 0) if isinstance(current, dict) else 0
            if revision != conversation.revision:
                raise ValueError("This conversation changed in another process. Retry the message.")
            records[customer_id] = dict(summary=conversation.summary, history=conversation.history,
                                        revision=revision + 1)
            write_object(self.path, records)

    def get_history(self, customer_id):
        return self.get(customer_id).history

    def count_turns(self, customer_id):
        return len(self.get_history(customer_id)) // 2

    def clear_history(self, customer_id):
        previous = self.get(customer_id)
        self.save(customer_id, Conversation(revision=previous.revision))
