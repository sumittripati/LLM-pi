import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from config.settings import BASE_DIR, MAX_COMPLETION_TOKENS, STRONG_MODEL, TEMPERATURE
from schemas import TriageResult

DEFAULT_CACHE_PATH = BASE_DIR / "data" / "cache.sqlite3"


def generate_cache_key(customer_id, message, history, summary, model_name, prompt_text, repair_prompt):
    message_hash = hashlib.sha256(message.strip().encode("utf-8")).hexdigest()
    payload = [
        message_hash, customer_id, history, summary, model_name, STRONG_MODEL,
        prompt_text, repair_prompt, TriageResult.model_json_schema(),
        TEMPERATURE, MAX_COMPLETION_TOKENS,
    ]
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class ResponseCache:
    def __init__(self, file_path=DEFAULT_CACHE_PATH, *, enabled=None):
        self.path = Path(file_path)
        self.enabled = (os.getenv("CACHE_ENABLED", "true").lower() == "true"
                        if enabled is None else enabled)
        self.ttl = int(os.getenv("CACHE_TTL_SECONDS", "86400"))
        self.max_entries = int(os.getenv("CACHE_MAX_ENTRIES", "1000"))
        if self.ttl <= 0 or self.max_entries <= 0:
            raise ValueError("Cache TTL and size must be positive")
        self.hits = self.misses = self.bypasses = 0
        if self.enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("""
                    CREATE TABLE IF NOT EXISTS responses (
                        key TEXT PRIMARY KEY, created REAL NOT NULL, result TEXT NOT NULL
                    )
                """)

    def get(self, key):
        if not self.enabled:
            self.bypasses += 1
            return None
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT result FROM responses WHERE key = ? AND created > ?",
                (key, time.time() - self.ttl),
            ).fetchone()
        if row:
            try:
                result = TriageResult.model_validate_json(row[0])
            except ValueError:
                pass
            else:
                self.hits += 1
                return result
        self.misses += 1
        return None

    def set(self, key, result):
        if not self.enabled:
            return
        now = time.time()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM responses WHERE created <= ?", (now - self.ttl,))
            db.execute(
                "INSERT OR REPLACE INTO responses (key, created, result) VALUES (?, ?, ?)",
                (key, now, result.model_dump_json()),
            )
            db.execute("""
                DELETE FROM responses WHERE key IN (
                    SELECT key FROM responses ORDER BY created DESC, rowid DESC LIMIT -1 OFFSET ?
                )
            """, (self.max_entries,))
