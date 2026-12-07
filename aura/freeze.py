"""Code fingerprint used to freeze the system before test runs (rule 4)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FROZEN_FILES = ["aura/__init__.py", "aura/clients.py", "aura/parse.py", "aura/pipeline.py",
                "aura/report.py", "aura/freeze.py", "scripts/run.py", "config/prices.json",
                "config/run_settings.json"]
FREEZE_RECORD = ROOT / "config" / "code_freeze.json"


def code_hash() -> str:
    h = hashlib.sha256()
    for rel in FROZEN_FILES:
        p = ROOT / rel
        h.update(rel.encode() + b"\0")
        h.update(p.read_bytes() if p.exists() else b"<missing>")
        h.update(b"\0")
    return h.hexdigest()


def frozen_hash() -> str | None:
    if not FREEZE_RECORD.exists():
        return None
    return json.loads(FREEZE_RECORD.read_text())["code_sha256"]
