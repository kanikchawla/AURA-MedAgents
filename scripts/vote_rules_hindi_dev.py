"""Choose a voting rule on the 94-question Hindi DEV set (no API calls). Rules and pass mark fixed before the run (D30).

Input: a full_norag run at threshold 1.01, so every question has stage 1, Agents A and B. The frozen gate (0.92) is
applied here; a rule only decides the questions the gate would escalate. The current system is the majority vote plus
Selective Catfish. A rule is adopted only if it gets at least MARGIN more questions right than the current system,
because repeated runs differ by 2-3 questions (D28). Test runs are not read. Writes results/vote_rules_hindi_dev.json.
"""
import ast
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE, MARGIN = 0.92, 3
ORDER = {1: 0, 0: 1, 2: 2}  # ties: Agent A, stage 1, Agent B, as in the pipeline


def conf(a):
    return float(a.get("confidence") or 0)


def vote(ag, weight):
    score = defaultdict(float)
    for i, a in ag:
        score[a["answer"]] += weight(a)
    best = max(score.values())
    return next(a["answer"] for i, a in sorted(ag, key=lambda x: ORDER[x[0]]) if best - score[a["answer"]] < 1e-9)


def most_confident(ag):
    return max(sorted(ag, key=lambda x: ORDER[x[0]]), key=lambda x: conf(x[1]))[1]["answer"]


RULES = {
    "majority": lambda ag: vote(ag, lambda a: 1.0),
    "sum_of_confidences": lambda ag: vote(ag, conf),
    "most_confident_agent": most_confident,
    "agent_a_first": lambda ag: min(ag, key=lambda x: ORDER[x[0]])[1]["answer"],
    "stage1_and_a_by_confidence": lambda ag: most_confident([x for x in ag if x[0] != 2] or ag),
}


def main():
    folders = sorted((ROOT / "runs").glob("*_medmcqa_dev94_hi_full_norag_t1.01"))
    assert len(folders) == 1, folders
    rows = [json.loads(x) for x in (folders[0] / "results.jsonl").read_text().splitlines() if x.strip()]
    assert len(rows) == 94, len(rows)
    correct = dict.fromkeys(["current (majority + catfish)", "stage1_only", *RULES], 0)
    esc = oracle = 0
    for r in rows:
        agents = r["agents"] if isinstance(r["agents"], list) else ast.literal_eval(r["agents"])
        ok = [(i, a) for i, a in enumerate(agents[:3]) if a.get("valid") in (True, "True")]
        s1 = dict(ok).get(0)
        correct["stage1_only"] += bool(s1) and s1["answer"] == r["gold"]
        if s1 and s1.get("confidence") is not None and conf(s1) >= GATE:
            for k in correct:
                if k != "stage1_only":
                    correct[k] += s1["answer"] == r["gold"]
            oracle += s1["answer"] == r["gold"]
            continue
        esc += 1
        oracle += any(a["answer"] == r["gold"] for _, a in ok)
        correct["current (majority + catfish)"] += r["prediction"] == r["gold"]
        for k, f in RULES.items():
            correct[k] += bool(ok) and f(ok) == r["gold"]
    cur = correct["current (majority + catfish)"]
    best = max(RULES, key=lambda k: correct[k])
    out = {"run": folders[0].name, "questions": len(rows), "escalated_at_gate": esc, "correct": correct,
           "oracle": oracle, "margin_needed": MARGIN, "best_rule": best, "gain_over_current": correct[best] - cur,
           "adopt": correct[best] - cur >= MARGIN}
    # Reported after the choice above (not used for it): the same run without the gate, i.e. always escalate.
    out["always_escalate_correct"] = sum(r["prediction"] == r["gold"] for r in rows)
    def tok(calls):
        return sum((c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0) for c in calls)
    passed = [r["agents"][0].get("valid") and conf(r["agents"][0]) >= GATE for r in rows]
    out["tokens_per_question_always_escalate"] = round(sum(tok(r["calls"]) for r in rows) / len(rows), 1)
    out["tokens_per_question_gated"] = round(sum(tok(r["calls"][:1] if p else r["calls"])
                                                 for r, p in zip(rows, passed)) / len(rows), 1)
    (ROOT / "results" / "vote_rules_hindi_dev.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
