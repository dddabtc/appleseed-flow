"""File-based execution persistence helpers."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class PersistenceManager:
    """Manage file-based execution metadata for resume and auditability."""

    def __init__(
        self,
        config: dict[str, Any] | None,
        flow_id: str,
        execution_id: str | None = None,
    ) -> None:
        cfg = dict(config or {})
        self.flow_id = flow_id
        self.execution_id = execution_id
        self.enabled = bool(cfg)
        self.root_dir = Path(cfg.get("root_dir", ".appleseed-flow")) / flow_id
        self.ledger_name = cfg.get("ledger_file", "ledger.jsonl")
        self.status_name = cfg.get("status_file", "status.json")
        self.checkpoint_every_step = cfg.get("checkpoint_every_step", True)
        self.resume_enabled = cfg.get("resume", False)
        self.artifact_policy = cfg.get("artifact_policy", "none")
        self.artifacts_dir = self.root_dir / "artifacts"
        self.init_dirs()

    def bind_execution(self, execution_id: str) -> None:
        self.execution_id = execution_id
        self.init_dirs()

    def init_dirs(self) -> None:
        if not self.enabled:
            return
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    @property
    def ledger_path(self) -> Path:
        return self.root_dir / self.ledger_name

    @property
    def status_path(self) -> Path:
        return self.root_dir / self.status_name

    def append_ledger(self, entry: dict[str, Any]) -> None:
        if not self.enabled:
            return
        enriched = {
            "flow_id": self.flow_id,
            "execution_id": self.execution_id,
            "timestamp": time.time(),
            **entry,
        }
        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(enriched, sort_keys=True))
            handle.write("\n")

    def write_status(self, state: Any) -> None:
        if not self.enabled:
            return
        payload = state.to_dict() if hasattr(state, "to_dict") else dict(state)
        self.status_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def save_artifact(self, name: str, payload: Any) -> Path | None:
        if not self.enabled or self.artifact_policy == "none":
            return None
        path = self.artifacts_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        return path

    def detect_resume(self) -> str | None:
        if not self.enabled or not self.resume_enabled or not self.status_path.exists():
            return None
        payload = json.loads(self.status_path.read_text(encoding="utf-8"))
        execution_id = payload.get("execution_id")
        status = payload.get("status")
        if execution_id and status in {"pending", "running", "paused", "failed"}:
            return str(execution_id)
        return None
