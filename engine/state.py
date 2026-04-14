"""State persistence with SQLite backend and abstract interface."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Protocol


# ── Abstract interface ───────────────────────────────────────────────


class StateStore(Protocol):
    """Abstract state persistence interface.

    v1: SQLite (default).
    Future: Postgres, Redis — swap without changing flow code.
    """

    def save_checkpoint(self, execution_id: str, state: dict) -> None: ...
    def load_checkpoint(self, execution_id: str) -> Optional[dict]: ...
    def append_history(self, execution_id: str, entry: dict) -> None: ...
    def get_history(self, execution_id: str) -> list[dict]: ...
    def save_flow_snapshot(self, execution_id: str, flow: dict) -> None: ...


# ── Execution state dataclass ────────────────────────────────────────


@dataclass
class ExecutionState:
    """In-memory representation of an execution's state."""

    execution_id: str
    flow_id: str
    flow_version: str
    status: str = "pending"  # pending | running | completed | failed | paused
    current_step_index: int = 0
    current_step_id: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    cost_usd: float = 0.0
    step_retries: dict[str, int] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    error: Optional[str] = None
    error_type: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "flow_id": self.flow_id,
            "flow_version": self.flow_version,
            "status": self.status,
            "current_step_index": self.current_step_index,
            "current_step_id": self.current_step_id,
            "data": self.data,
            "cost_usd": self.cost_usd,
            "step_retries": self.step_retries,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "error": self.error,
            "error_type": self.error_type,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ExecutionState":
        return cls(
            execution_id=d["execution_id"],
            flow_id=d["flow_id"],
            flow_version=d["flow_version"],
            status=d.get("status", "pending"),
            current_step_index=d.get("current_step_index", 0),
            current_step_id=d.get("current_step_id", ""),
            data=d.get("data", {}),
            cost_usd=d.get("cost_usd", 0.0),
            step_retries=d.get("step_retries", {}),
            created_at=d.get("created_at", time.time()),
            updated_at=d.get("updated_at", time.time()),
            error=d.get("error"),
            error_type=d.get("error_type"),
        )


# ── SQLite implementation ────────────────────────────────────────────


class SQLiteStateStore:
    """SQLite-backed state store. Single file, synchronous for v1 simplicity."""

    def __init__(self, db_path: str | Path = "appleseed_flow.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._init_tables()

    def _init_tables(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS checkpoints (
                execution_id TEXT PRIMARY KEY,
                state_json   TEXT NOT NULL,
                updated_at   REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS history (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                execution_id TEXT NOT NULL,
                entry_json   TEXT NOT NULL,
                created_at   REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_history_exec
                ON history(execution_id);

            CREATE TABLE IF NOT EXISTS flow_snapshots (
                execution_id TEXT PRIMARY KEY,
                flow_json    TEXT NOT NULL,
                created_at   REAL NOT NULL
            );
            """
        )
        self._conn.commit()

    def save_checkpoint(self, execution_id: str, state: dict) -> None:
        now = time.time()
        self._conn.execute(
            """INSERT INTO checkpoints (execution_id, state_json, updated_at)
               VALUES (?, ?, ?)
               ON CONFLICT(execution_id) DO UPDATE SET
                 state_json = excluded.state_json,
                 updated_at = excluded.updated_at""",
            (execution_id, json.dumps(state), now),
        )
        self._conn.commit()

    def load_checkpoint(self, execution_id: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT state_json FROM checkpoints WHERE execution_id = ?",
            (execution_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    def append_history(self, execution_id: str, entry: dict) -> None:
        self._conn.execute(
            """INSERT INTO history (execution_id, entry_json, created_at)
               VALUES (?, ?, ?)""",
            (execution_id, json.dumps(entry), time.time()),
        )
        self._conn.commit()

    def get_history(self, execution_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT entry_json FROM history WHERE execution_id = ? ORDER BY id",
            (execution_id,),
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def save_flow_snapshot(self, execution_id: str, flow: dict) -> None:
        self._conn.execute(
            """INSERT INTO flow_snapshots (execution_id, flow_json, created_at)
               VALUES (?, ?, ?)
               ON CONFLICT(execution_id) DO UPDATE SET
                 flow_json = excluded.flow_json,
                 created_at = excluded.created_at""",
            (execution_id, json.dumps(flow), time.time()),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "SQLiteStateStore":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
