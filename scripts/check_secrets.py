"""Pre-commit guard: block commits that stage .env files or contain a current API key value.

Installed as .git/hooks/pre-commit. Prints only file names, never the matched value.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("SARVAM_API_KEY", "KRUTRIM_API_KEY", "HF_TOKEN")


def key_values() -> list[str]:
    vals = [os.getenv(n) for n in NAMES]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() in NAMES:
                vals.append(v.strip().strip('"').strip("'"))
    return [v for v in vals if v and len(v) >= 8]


def main() -> int:
    staged = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
                            capture_output=True, text=True, cwd=ROOT).stdout.split()
    bad = [f for f in staged if Path(f).name.startswith(".env") and Path(f).name != ".env.example"]
    keys = key_values()
    for f in staged:
        blob = subprocess.run(["git", "show", f":{f}"], capture_output=True, cwd=ROOT).stdout
        text = blob.decode("utf-8", errors="ignore")
        if any(k in text for k in keys):
            bad.append(f)
    if bad:
        print("BLOCKED: possible secret in staged files:", ", ".join(sorted(set(bad))))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
