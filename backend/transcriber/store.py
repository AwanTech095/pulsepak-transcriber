"""Persistent local metadata; the main app lifecycle handles explicit removal."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, root: Path, *, recover=True):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "jobs.sqlite3"
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        if recover:
            self.recover_unfinished()

    def recover_unfinished(self):
        for job in self.list():
            if job["status"] in {"queued", "processing"}:
                job.update(status="failed", error="App stopped before the result was saved. A paid request may have completed; it was not retried.")
                attempts = job.get('attempts') or []
                if attempts and attempts[-1].get('status') == 'processing':
                    attempts[-1].update(status='interrupted', finished_at=datetime.now(timezone.utc).isoformat(), error=job['error'])
                self.save(job)

    def connect(self):
        return sqlite3.connect(self.db)

    def save(self, job):
        with self.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                         (job["id"], json.dumps(job, ensure_ascii=False)))

    def get(self, job_id):
        with self.connect() as conn:
            row = conn.execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT payload FROM jobs ORDER BY rowid DESC").fetchall()
        return [json.loads(row[0]) for row in rows]

    def delete(self, job_id):
        with self.connect() as conn:
            conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
