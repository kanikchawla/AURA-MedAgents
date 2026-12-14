"""Repeat a test run with fresh API calls, to measure run-to-run variation (D28).

scripts/run.py reuses every earlier reply from the call cache (runs/calls.jsonl), so running it again would
reproduce the old answers exactly. This wrapper runs the unchanged, frozen run.py with one difference: the
call cache starts empty, so every call is made again. New calls are still appended to runs/calls.jsonl (the
spend ledger and the budget guard keep working). The frozen files are not modified, so the code hash is
unchanged and run.py's freeze check still applies.

Usage: python scripts/repeat_run.py --repeat 1 --dataset medqa_test --modes full_norag --max-spend-rs 30
Each run folder gets a repeat.json note.
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("run_frozen", ROOT / "scripts" / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class FreshCaller(run.Caller):
    """Same as Caller, but ignores earlier replies so every call is made again."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cache = {}


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--repeat" not in argv:
        sys.exit("give --repeat N (which repeat this is)")
    i = argv.index("--repeat")
    rep = int(argv[i + 1])
    del argv[i:i + 2]
    before = set((ROOT / "runs").iterdir())
    run.Caller = FreshCaller
    sys.argv = [str(ROOT / "scripts" / "run.py")] + argv
    status = run.main()
    for d in sorted(set((ROOT / "runs").iterdir()) - before):
        if d.is_dir():
            (d / "repeat.json").write_text(json.dumps(
                {"repeat": rep, "fresh_calls": True, "script": "scripts/repeat_run.py",
                 "note": "same frozen code, data and settings; call cache disabled (D28)"}, indent=2) + "\n")
            print("repeat note written:", d.name)
    sys.exit(status)
