"""Post-hoc analysis of the confidence gate from existing test runs (no API calls, no result file edited).

For each test set it reads the full_norag run (which holds stage 1, Agents A and B, and Catfish) and the
adaptive run, and writes results/gate_analysis.json:
  - stage-1 accuracy on accepted vs escalated questions (is the gate separating easy from hard?)
  - per-agent accuracy on escalated questions, the vote, Catfish, and the oracle (any agent right)
  - AUROC of the stage-1 self-reported confidence for predicting a correct stage-1 answer
  - model seconds per question from each run summary
"""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = {
    "medqa_test": "20261207T214327Z_medqa_test",
    "medmcqa_test_hi2en": "20261208T035747Z_medmcqa_test_hi2en",
    "medmcqa_test_hi": "20261208T082920Z_medmcqa_test_hi",
    "oldset_hi2en": "20261208T115231Z_medmcqa_oldset_test_hi2en",
    "oldset_hi": "20261208T162001Z_medmcqa_oldset_test_hi",
}


def rows(folder):
    out = {}
    for line in (ROOT / "runs" / folder / "results.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if not isinstance(r["agents"], list):
                r["agents"] = ast.literal_eval(r["agents"])
            out[r["id"]] = r
    return out


def right(agent, gold):
    return bool(agent.get("valid")) and str(agent.get("valid")) != "False" and agent.get("answer") == gold


def auroc(pos, neg):
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return round(wins / (len(pos) * len(neg)), 4)


report = {}
for name, prefix in SETS.items():
    full = rows(f"{prefix}_full_norag_t0.92")
    adap = rows(f"{prefix}_adaptive_t0.92")
    acc = {"n": 0, "s1_right": 0}
    esc = {"n": 0, "s1_right": 0, "a_right": 0, "b_right": 0, "vote_right": 0, "final_full_norag_right": 0,
           "oracle_any_agent_right": 0, "none_right": 0}
    conf_right, conf_wrong = [], []
    for qid, r in full.items():
        gold = r["gold"]
        s1 = r["agents"][0]
        c = s1.get("confidence")
        if isinstance(c, (int, float)) and right(s1, gold) is not None:
            (conf_right if right(s1, gold) else conf_wrong).append(float(c))
        if not r["escalated"]:
            acc["n"] += 1
            acc["s1_right"] += right(s1, gold)
            continue
        esc["n"] += 1
        ag = r["agents"]
        flags = [right(a, gold) for a in ag[:3]]
        esc["s1_right"] += flags[0]
        esc["a_right"] += flags[1] if len(flags) > 1 else 0
        esc["b_right"] += flags[2] if len(flags) > 2 else 0
        esc["vote_right"] += bool(adap[qid]["correct"])
        esc["final_full_norag_right"] += bool(r["correct"])
        esc["oracle_any_agent_right"] += any(flags)
        esc["none_right"] += not any(flags)
    secs = {m: json.loads((ROOT / "runs" / f"{prefix}_{m}_t0.92" / "summary.json").read_text()).get("model_seconds_per_question")
            for m in ("adaptive", "full_norag")}
    report[name] = {"accepted": acc, "escalated": esc,
                    "stage1_confidence_auroc": auroc(conf_right, conf_wrong),
                    "stage1_conf_values": sorted(set(conf_right + conf_wrong)),
                    "model_seconds_per_question": secs}

(ROOT / "results" / "gate_analysis.json").write_text(json.dumps(report, indent=1) + "\n")
for k, v in report.items():
    a, e = v["accepted"], v["escalated"]
    print(f"{k}: accepted {a['s1_right']}/{a['n']} | escalated n={e['n']} s1 {e['s1_right']} A {e['a_right']} B {e['b_right']} "
          f"vote {e['vote_right']} final {e['final_full_norag_right']} oracle {e['oracle_any_agent_right']} none {e['none_right']} "
          f"| AUROC {v['stage1_confidence_auroc']} | sec/q {v['model_seconds_per_question']}")
