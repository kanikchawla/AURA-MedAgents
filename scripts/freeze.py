"""Freeze the code before test runs (rule 4).

Usage:  .venv/bin/python scripts/freeze.py

Refuses unless the git tree is clean (so the hash matches a commit) and the dev-chosen threshold
is set in config/run_settings.json. Writes config/code_freeze.json and prints the line to add to
DEVIATIONS.md. Commit both afterwards. A changed hash later makes scripts/run.py refuse test runs.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aura.freeze import FREEZE_RECORD, FROZEN_FILES, code_hash  # noqa: E402


def main() -> int:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *FROZEN_FILES],
                           capture_output=True, text=True, cwd=ROOT).stdout.strip()
    if dirty:
        print("REFUSED: commit these first:\n" + dirty)
        return 2
    settings = json.loads((ROOT / "config" / "run_settings.json").read_text())
    if settings.get("threshold") is None:
        print("REFUSED: set the dev-chosen threshold in config/run_settings.json first.")
        return 2
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    rec = {"code_sha256": code_hash(), "git_commit": commit, "files": FROZEN_FILES,
           "threshold": settings["threshold"],
           "frozen_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    FREEZE_RECORD.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps(rec, indent=2))
    print(f"\nDEVIATIONS.md line:\n- Frozen {rec['frozen_utc']}: code SHA-256 `{rec['code_sha256']}` "
          f"at commit `{commit[:12]}`, threshold {rec['threshold']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
