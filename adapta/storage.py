"""Tiny SQLite run history so teachers can reopen past adaptations."""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .models import PipelineResult

def _default_path() -> str:
    return os.getenv("ADAPTA_DB_PATH", "adapta_runs.sqlite3")

SCHEMA = """CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  title TEXT NOT NULL,
  provider TEXT NOT NULL,
  avg_score REAL NOT NULL,
  payload TEXT NOT NULL
)"""


def _conn(path: str | None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or _default_path())
    conn.execute(SCHEMA)
    return conn


def save_run(result: PipelineResult, path: str | None = None) -> int:
    avg = sum(r.critic.score for r in result.results) / max(1, len(result.results))
    with closing(_conn(path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO runs (created_at, title, provider, avg_score, payload) VALUES (?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), result.lesson.title, result.provider,
             round(avg, 1), result.model_dump_json()),
        )
        return int(cur.lastrowid)


def list_runs(limit: int = 20, path: str | None = None) -> list[tuple[int, str, str, str, float]]:
    with closing(_conn(path)) as conn:
        return conn.execute(
            "SELECT id, created_at, title, provider, avg_score FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()


def load_run(run_id: int, path: str | None = None) -> PipelineResult | None:
    with closing(_conn(path)) as conn:
        row = conn.execute("SELECT payload FROM runs WHERE id = ?", (run_id,)).fetchone()
    return PipelineResult.model_validate_json(row[0]) if row else None
