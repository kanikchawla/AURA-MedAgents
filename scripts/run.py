"""Run AURA-MedAgents modes on one dataset. Every invocation writes NEW run folders.

Examples
  Offline, no API calls, no cost (writes to runs_mock/):
    .venv/bin/python scripts/run.py --mock --dataset medqa_dev --modes all_norag --threshold 0.8
  Dev pilot (paid; needs prices in config/prices.json and keys in the environment / .env):
    .venv/bin/python scripts/run.py --dataset medqa_dev --modes s105low,sarvam105,s105conv --max-spend-rs 50
  Test (paid; needs a frozen code hash and the threshold in config/run_settings.json):
    .venv/bin/python scripts/run.py --dataset medqa_test --modes adaptive --max-spend-rs 200
  Finish an interrupted run in its own folder:
    .venv/bin/python scripts/run.py --resume runs/<folder> --max-spend-rs 50

Mode groups: all_norag = s105low,sarvam105,s105conv,adaptive,full_norag.
Exit codes: 0 done, 2 stopped (auth error, budget guard or early-failure guard); partial
results stay in the run folder and can be finished with --resume.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from aura.clients import BudgetExceeded, Caller, FatalAPIError, ModelSpec, OpenAIBackend, model_specs  # noqa: E402
from aura.freeze import code_hash, frozen_hash  # noqa: E402
from aura.pipeline import BASELINES, BM25, MODES, MULTI, Pipeline  # noqa: E402
from aura.report import summarize  # noqa: E402

GROUPS = {"all_norag": ["s105low", "sarvam105", "s105conv", "adaptive", "full_norag"],
          "baselines": list(BASELINES)}
NEEDS = {"s105low": {"s105low"}, "sarvam105": {"sarvam105"}, "s105conv": {"s105conv"},
         **{m: {"s105low", "sarvam105", "s105conv"} for m in MULTI}}
EARLY_FAIL = 5  # stop if a model's first 5 fresh replies are all unusable


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def git_commit() -> str | None:
    r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT)
    return r.stdout.strip() or None


def load_questions(path: Path) -> list[dict]:
    qs = read_jsonl(path)
    ids = [q["question_id"] for q in qs]
    assert len(ids) == len(set(ids)), "duplicate question ids"
    assert all(set(q["options"]) == set("ABCD") and q["answer_idx"] in "ABCD" for q in qs)
    return qs


def mock_specs() -> dict[str, ModelSpec]:
    return {k: ModelSpec(k, f"{k}-mock", "mock://local", "NONE") for k in ("s105low", "sarvam105", "s105conv")}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", help="name of data/<name>.jsonl, e.g. medqa_dev")
    p.add_argument("--modes", help="comma list of modes or a group: " + ", ".join(list(MODES) + list(GROUPS)))
    p.add_argument("--threshold", type=float, help="dev only; test runs read config/run_settings.json")
    p.add_argument("--docs", type=Path, default=ROOT / "data" / "guidelines.jsonl")
    p.add_argument("--limit", type=int, help="first N questions only (debugging)")
    p.add_argument("--max-spend-rs", type=float, help="hard cap for this invocation (required unless --mock)")
    p.add_argument("--mock", action="store_true", help="offline fake backend, writes to runs_mock/")
    p.add_argument("--resume", type=Path, help="finish an interrupted run folder (same code, data, settings)")
    p.add_argument("--runs-root", type=Path, help="mock only: write runs and the call cache here (tests)")
    args = p.parse_args()
    load_dotenv(ROOT / ".env", override=False)

    if args.resume:
        cfg = json.loads((args.resume / "config.json").read_text())
        args.mock, args.dataset, modes = cfg["mock"], cfg["dataset"], [cfg["mode"]]
        args.threshold, args.limit = cfg["threshold"], cfg["limit"]
    else:
        if not args.dataset or not args.modes:
            p.error("--dataset and --modes are required (or --resume)")
        modes = []
        for m in args.modes.split(","):
            modes += GROUPS.get(m.strip(), [m.strip()])
        bad = [m for m in modes if m not in MODES]
        if bad:
            p.error(f"unknown modes {bad}")
    if not args.mock and args.max_spend_rs is None:
        p.error("--max-spend-rs is required for paid runs")

    data_path = ROOT / "data" / f"{args.dataset}.jsonl"
    qs = load_questions(data_path)
    if args.limit:
        qs = qs[:args.limit]
    is_test = "_test" in args.dataset
    chash = code_hash()
    settings = json.loads((ROOT / "config" / "run_settings.json").read_text())
    if is_test and not args.mock:
        if frozen_hash() != chash:
            print("REFUSED: test split needs frozen code (scripts/freeze.py) and an unchanged hash.")
            return 2
        if settings.get("threshold") is None:
            print("REFUSED: set the dev-chosen threshold in config/run_settings.json before freezing.")
            return 2
        if args.threshold is not None and args.threshold != settings["threshold"] and not args.resume:
            print("REFUSED: --threshold may not override the frozen threshold on test.")
            return 2
        args.threshold = settings["threshold"]
    if any(m in MULTI for m in modes) and args.threshold is None:
        p.error("multi-agent modes need --threshold (dev) or a frozen threshold (test)")

    retriever = None
    if any(m in ("rag", "full") for m in modes):
        if not args.docs.exists():
            p.error("rag/full need data/guidelines.jsonl (not built; see DEVIATIONS.md D4)")
        retriever = BM25(read_jsonl(args.docs))

    if args.runs_root and not args.mock:
        p.error("--runs-root is only for --mock runs")
    runs_root = args.runs_root or ROOT / ("runs_mock" if args.mock else "runs")
    specs = mock_specs() if args.mock else model_specs()
    missing = sorted({k for m in modes for k in NEEDS[m]} - set(specs))
    if missing:
        print(f"REFUSED: models not configured: {missing}")
        return 2
    prices_cfg = json.loads((ROOT / "config" / "prices.json").read_text())
    prices = ({k: {"input": 1.0, "output": 1.0} for k in specs} if args.mock else prices_cfg["models"])
    if args.mock:
        from aura.mock import MockBackend
        backend = MockBackend()
    else:
        backend = OpenAIBackend()
    caller = Caller(backend, runs_root, prices, specs,
                    max_spend_rs=args.max_spend_rs if args.max_spend_rs is not None else 1e9,
                    sleep=(lambda s: None) if args.mock else __import__("time").sleep)
    pipe = Pipeline(caller, args.threshold, retriever)

    order = sorted(modes, key=lambda m: MODES.index(m))  # baselines first so the cache fills
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    status = 0
    summaries = []
    for mode in order:
        cfg = {"mode": mode, "dataset": args.dataset, "data_sha256": sha256(data_path),
               "question_ids": [q["question_id"] for q in qs], "limit": args.limit,
               "threshold": args.threshold if mode in MULTI else None,
               "docs_sha256": sha256(args.docs) if mode in ("rag", "full") else None,
               "code_sha256": chash, "frozen_code_sha256": frozen_hash(), "git_commit": git_commit(),
               "models": {k: {"model_id": s.model_id, "host": urlparse(s.base_url).netloc or s.base_url,
                              "extra_body": s.extra_body} for k, s in specs.items()},
               "prices": prices, "mock": args.mock}
        if args.resume:
            out = args.resume
            old = json.loads((out / "config.json").read_text())
            keep = ("mode", "dataset", "data_sha256", "question_ids", "threshold", "docs_sha256", "code_sha256")
            diff = [k for k in keep if old.get(k) != cfg.get(k)]
            if diff:
                print(f"REFUSED: resume would change {diff}; start a new run instead.")
                return 2
        else:
            tag = f"_t{args.threshold}" if mode in MULTI else ""
            out = runs_root / f"{stamp}_{args.dataset}_{mode}{tag}"
            out.mkdir(parents=True, exist_ok=False)
            cfg["created_utc"] = stamp
            (out / "config.json").write_text(json.dumps(cfg, indent=2) + "\n")
        res_path = out / "results.jsonl"
        rows = read_jsonl(res_path) if res_path.exists() else []
        done = {r["id"] for r in rows}
        fresh_fail = {}
        try:
            for q in qs:
                if q["question_id"] in done:
                    continue
                r = pipe.run(q, mode)
                with res_path.open("a") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                rows.append(r)
                for c in r["calls"]:
                    if not c["cache_hit"]:
                        st = fresh_fail.setdefault(c["model"], {"n": 0, "ok": 0})
                        st["n"] += 1
                        st["ok"] += c["parse_method"] != "unparsed"
                print(f"{mode} {len(rows)}/{len(qs)} pred={r['prediction']} gold={r['gold']}"
                      f" esc={r['escalated']} catfish={r['catfish']}", flush=True)
                dead = [m for m, st in fresh_fail.items() if st["n"] >= EARLY_FAIL and st["ok"] == 0]
                if dead:
                    raise BudgetExceeded(f"early-failure guard: first {EARLY_FAIL} fresh replies of "
                                         f"{dead} were all unusable; check provider settings")
        except (FatalAPIError, BudgetExceeded) as e:
            print(f"STOPPED ({type(e).__name__}): {e}")
            status = 2
        s = summarize(mode, rows)
        s.update(run_folder=str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out),
                 complete=len(rows) == len(qs),
                 spent_rs_this_invocation=round(caller.spent_now, 4),
                 spent_rs_all_time=round(caller.spent_before + caller.spent_now, 4))
        (out / "summary.json").write_text(json.dumps(s, indent=2) + "\n")
        summaries.append(s)
        print(json.dumps(s))
        if status:
            break
    return status


if __name__ == "__main__":
    sys.exit(main())
