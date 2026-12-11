import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from config.settings import BASE_DIR, MAX_COMPLETION_TOKENS, STRONG_MODEL, TEMPERATURE
from utils.json_store import locked, read_object, write_object
from models.schemas import TriageResult

DEFAULT_CACHE_PATH = BASE_DIR / "data" / "cache.json"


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
            with locked(self.path):
                if not self.path.exists():
                    entries = {}
                    old = self.path.with_suffix(".sqlite3")
                    if old.exists():
                        with closing(sqlite3.connect(old)) as db:
                            for key, created, raw in db.execute("SELECT key, created, result FROM responses"):
                                entries[key] = dict(created_at=created, result=json.loads(raw))
                    write_object(self.path, entries)

    def _entries(self):
        try:
            return read_object(self.path)
        except ValueError:
            return {}

    def get(self, key):
        if not self.enabled:
            self.bypasses += 1
            return None
        entry = self._entries().get(key)
        try:
            if entry and entry["created_at"] > time.time() - self.ttl:
                result = TriageResult.model_validate(entry["result"])
                self.hits += 1
                return result
        except (KeyError, ValueError, TypeError):
            pass
        self.misses += 1
        return None

    def set(self, key, result, customer_id=None):
        if not self.enabled:
            return
        now = time.time()
        with locked(self.path):
            entries = {k: v for k, v in self._entries().items()
                       if isinstance(v, dict) and isinstance(v.get("created_at"), (float, int))
                       and v["created_at"] > now - self.ttl}
            entries[key] = dict(customer_id=customer_id, created_at=now, result=result.model_dump())
            newest = sorted(entries, key=lambda k: entries[k]["created_at"], reverse=True)
            write_object(self.path, {k: entries[k] for k in newest[:self.max_entries]})

    def clear_customer(self, customer_id):
        if self.enabled:
            with locked(self.path):
                write_object(self.path, {k: v for k, v in self._entries().items()
                                         if v.get("customer_id") != customer_id})

    def clear(self):
        if self.enabled:
            with locked(self.path):
                write_object(self.path, {})
        self.hits = self.misses = self.bypasses = 0

    def stats(self):
        total = self.hits + self.misses
        return dict(hits=self.hits, misses=self.misses, bypasses=self.bypasses,
                    total_lookups=total, hit_rate=round(100 * self.hits / total, 2) if total else 0,
                    entries=len(self._entries()) if self.enabled else 0)
