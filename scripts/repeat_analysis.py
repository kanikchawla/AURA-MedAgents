"""Run-to-run variation of the MedQA test results (D28). Reads the original full_norag run and the repeats
made by scripts/repeat_run.py, and writes results/repeat_analysis.json. No API calls.

From each full_norag run three modes are read off: stage 1 alone (= s105low), adaptive (stage 1 if accepted,
otherwise the majority vote), and full_norag (the final answer)."""
import ast
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = "runs/20261207T214327Z_medqa_test_full_norag_t0.92"


def load(folder):
    out = {}
    for line in (ROOT / folder / "results.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            a = r["agents"] if isinstance(r["agents"], list) else ast.literal_eval(r["agents"])
            s1 = a[0]
            s1_pred = s1.get("answer") if str(s1.get("valid")) == "True" else None
            adaptive = r["vote_answer"] if r["escalated"] else s1_pred
            out[r["id"]] = {"gold": r["gold"], "s105low": s1_pred, "adaptive": adaptive,
                            "full_norag": r["prediction"], "escalated": bool(r["escalated"]),
                            "catfish": bool(r["catfish"])}
    return out


repeats = sorted(p for p in (ROOT / "runs").glob("*_medqa_test_full_norag_t0.92") if (p / "repeat.json").exists())
folders = [ORIGINAL] + [str(p.relative_to(ROOT)) for p in repeats]
runs = [load(f) for f in folders]
ids = sorted(set.intersection(*(set(r) for r in runs)))
rep = {"folders": folders, "questions": len(ids), "modes": {}}
for mode in ("s105low", "adaptive", "full_norag"):
    correct = [sum(r[q][mode] == r[q]["gold"] for q in ids) for r in runs]
    same = sum(len({r[q][mode] for r in runs}) == 1 for q in ids)
    always_right = sum(all(r[q][mode] == r[q]["gold"] for r in runs) for q in ids)
    ever_right = sum(any(r[q][mode] == r[q]["gold"] for r in runs) for q in ids)
    rep["modes"][mode] = {"correct_per_run": correct, "mean_correct": round(statistics.mean(correct), 2),
                          "sd_correct": round(statistics.stdev(correct), 2) if len(correct) > 1 else None,
                          "min": min(correct), "max": max(correct),
                          "same_answer_in_all_runs": same, "right_in_all_runs": always_right,
                          "right_in_at_least_one_run": ever_right}
rep["escalated_per_run"] = [sum(r[q]["escalated"] for q in ids) for r in runs]
rep["catfish_per_run"] = [sum(r[q]["catfish"] for q in ids) for r in runs]
rep["escalated_in_all_runs"] = sum(all(r[q]["escalated"] for r in runs) for q in ids)
rep["escalated_in_any_run"] = sum(any(r[q]["escalated"] for r in runs) for q in ids)
# paired: full_norag vs s105low within each run
rep["full_norag_vs_s105low_per_run"] = [
    {"full_right_s1_wrong": sum(r[q]["full_norag"] == r[q]["gold"] != r[q]["s105low"] for q in ids),
     "s1_right_full_wrong": sum(r[q]["s105low"] == r[q]["gold"] != r[q]["full_norag"] for q in ids)} for r in runs]
cost = []
for f in folders:
    s = json.loads((ROOT / f / "summary.json").read_text())
    cost.append({"tokens_per_question": s.get("tokens_per_question"), "cost_rs_standalone": s.get("cost_rs_standalone"),
                 "cost_rs_new_this_run": s.get("cost_rs_new_this_run"), "complete": s.get("complete", True)})
rep["per_run_cost"] = cost
(ROOT / "results" / "repeat_analysis.json").write_text(json.dumps(rep, indent=1) + "\n")
print(json.dumps(rep, indent=1))
