"""
Thread-safe, append-only JSON file storage.
Uses filelock to prevent concurrent write corruption.
Designed to be swapped for a DB adapter later.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from filelock import FileLock

from app.config import settings
from app.utils.logger import app_logger

_LOCK_SUFFIX = ".lock"


def _lock(path: Path) -> FileLock:
    return FileLock(str(path) + _LOCK_SUFFIX, timeout=10)


def _read(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        app_logger.error("Corrupt JSON in %s — returning empty list", path)
        return []


def _write(path: Path, data: list[dict]) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ── Public API ────────────────────────────────────────────────────────────────

def append_record(path: Path, record: dict) -> dict:
    """Append a single record (dict) to a JSON array file. Returns the record."""
    record.setdefault("id", str(uuid.uuid4()))
    record.setdefault("created_at", datetime.now(timezone.utc).isoformat())

    with _lock(path):
        data = _read(path)
        data.append(record)
        _write(path, data)

    app_logger.debug("Appended record %s → %s", record["id"], path.name)
    return record


def read_all(path: Path) -> list[dict]:
    """Return all records from a JSON array file (read-only, no lock needed)."""
    return _read(path)


def find_by_field(path: Path, field: str, value: Any) -> list[dict]:
    """Filter records by a specific field value."""
    return [r for r in _read(path) if r.get(field) == value]


def record_exists(path: Path, field: str, value: Any) -> bool:
    """Check whether any record has field == value (for dedup)."""
    return any(r.get(field) == value for r in _read(path))


def write_report(filename: str, content: str) -> Path:
    """Write a plain-text / markdown report to the reports directory."""
    out = settings.reports_dir / filename
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    app_logger.info("Report written → %s", out)
    return out


def read_report(filename: str) -> str | None:
    out = settings.reports_dir / filename
    if out.exists():
        return out.read_text(encoding="utf-8")
    return None


def list_reports() -> list[str]:
    return [f.name for f in sorted(settings.reports_dir.glob("*.md"), reverse=True)]
