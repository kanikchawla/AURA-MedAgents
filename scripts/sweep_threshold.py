"""Threshold sweep on DEV only, computed from an always-escalate run (no extra API calls).

Usage:  .venv/bin/python scripts/sweep_threshold.py runs/<..._medqa_dev_full_norag_t1.01>

The run must use --threshold above 1 so every question escalates. Because the escalation calls
do not depend on the threshold, the outcome for any threshold t is exact:
  Sarvam-105B (low effort) valid with confidence >= t  -> its answer, no escalation
  otherwise                              -> the logged vote (adaptive) / Catfish result (full_norag)
Also prints the Sarvam-105B (low effort) confidence histogram, to judge whether confidence is a usable trigger.
Writes threshold_sweep.json next to the run (a derived file).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    run = Path(sys.argv[1])
    cfg = json.loads((run / "config.json").read_text())
    if "_test" in cfg["dataset"]:
        print("REFUSED: thresholds are tuned on dev only.")
        return 2
    if cfg["mode"] not in ("full_norag", "full") or (cfg["threshold"] or 0) <= 1:
        print("Need a full_norag/full run made with --threshold above 1 (always escalate).")
        return 2
    rows = [json.loads(x) for x in (run / "results.jsonl").read_text().splitlines() if x.strip()]
    n = len(rows)
    first = [r["agents"][0] for r in rows]
    assert all(a["model"] == "s105low" for a in first)
    confs = sorted({a["confidence"] for a in first if a["valid"] and a["confidence"] is not None})
    grid = sorted(set([0.0] + confs + [1.01]))

    table = []
    for t in grid:
        acc_ad = acc_full = esc = cat = 0
        cost_full = 0.0
        for r, a in zip(rows, first):
            keep = a["valid"] and a["confidence"] is not None and a["confidence"] >= t
            if keep:
                acc_ad += a["answer"] == r["gold"]
                acc_full += a["answer"] == r["gold"]
                cost_full += r["calls"][0]["cost_rs"] or 0
            else:
                esc += 1
                cat += r["catfish"]
                acc_ad += r["vote_answer"] == r["gold"]
                acc_full += r["prediction"] == r["gold"]
                cost_full += sum(c["cost_rs"] or 0 for c in r["calls"])
        table.append({"threshold": t, "escalation_rate_pct": round(100 * esc / n, 1),
                      "catfish_rate_pct": round(100 * cat / n, 1),
                      "adaptive_correct": acc_ad, "full_norag_correct": acc_full,
                      "full_norag_cost_rs_per_q": round(cost_full / n, 4)})
    hist = Counter(round(a["confidence"], 2) for a in first if a["valid"] and a["confidence"] is not None)
    out = {"run": str(run), "questions": n,
           "s105low_valid": sum(a["valid"] for a in first),
           "s105low_confidence_missing": sum(a["valid"] and a["confidence"] is None for a in first),
           "s105low_confidence_histogram": dict(sorted(hist.items())),
           "s105low_correct": sum(a["answer"] == r["gold"] for r, a in zip(rows, first)),
           "table": table}
    (run / "threshold_sweep.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "table"}, indent=2))
    print(f"{'thr':>6} {'esc%':>6} {'cat%':>6} {'adapt':>6} {'full':>6} {'Rs/q':>8}")
    for row in table:
        print(f"{row['threshold']:>6.2f} {row['escalation_rate_pct']:>6} {row['catfish_rate_pct']:>6} "
              f"{row['adaptive_correct']:>6} {row['full_norag_correct']:>6} {row['full_norag_cost_rs_per_q']:>8}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
