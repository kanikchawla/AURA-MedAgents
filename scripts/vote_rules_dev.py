"""Can another way of combining the agents' answers beat the majority vote? DEV ONLY, no API calls.

Reads the one dev run that has all three voters on every question (MedQA dev, threshold 1.01) and scores a few
fixed rules. Test runs are deliberately not read: a rule may be applied to test only if it wins here (D29).
Writes results/vote_rules_dev.json.
"""
import ast
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261207T203828Z_medqa_dev_full_norag_t1.01"
NAMES = ["stage1", "agent_a", "agent_b"]


def weighted(ag, weight):
    score = defaultdict(float)
    for i, a in ag:
        score[a["answer"]] += weight(i, float(a.get("confidence") or 0))
    order = {1: 0, 0: 1, 2: 2}  # ties as in the pipeline: A, then stage 1, then B
    best = max(score.values())
    for i, a in sorted(ag, key=lambda x: order[x[0]]):
        if abs(score[a["answer"]] - best) < 1e-9:
            return a["answer"]


RULES = {
    "majority (current)": lambda ag: weighted(ag, lambda i, c: 1.0),
    "sum of confidences": lambda ag: weighted(ag, lambda i, c: c),
    "most confident agent": lambda ag: max(ag, key=lambda x: float(x[1].get("confidence") or 0))[1]["answer"],
    "agent_a only, else stage1": lambda ag: next(a for j in (1, 0, 2) for i, a in ag if i == j)["answer"],
}
rows = [json.loads(x) for x in (ROOT / "runs" / RUN / "results.jsonl").read_text().splitlines() if x.strip()]
correct = dict.fromkeys(RULES, 0)
oracle = logged = 0
for r in rows:
    agents = r["agents"] if isinstance(r["agents"], list) else ast.literal_eval(r["agents"])
    ag = [(i, a) for i, a in enumerate(agents[:3]) if a.get("valid") in (True, "True")]
    oracle += any(a["answer"] == r["gold"] for _, a in ag)
    logged += r["vote_answer"] == r["gold"]
    for k, f in RULES.items():
        correct[k] += f(ag) == r["gold"]
assert correct["majority (current)"] == logged, "majority rule does not reproduce the logged vote"
out = {"run": RUN, "questions": len(rows), "correct": correct, "oracle_any_agent_right": oracle}
(ROOT / "results" / "vote_rules_dev.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
