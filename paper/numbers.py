"""Print every number used in the conference paper, read from the project's result files only."""
import json
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ev = json.loads((R / "results/evaluation.json").read_text())
ov = json.loads((R / "results/old_vs_new.json").read_text())
print("== main table (dataset, mode, correct, acc, CI, valid, tok/q, Rs/q, esc%, catfish runs/helped/hurt, reasons)")
for t in ev["table"]:
    print(t["dataset"], t["mode"], t["correct"], t["accuracy_pct"], t["ci95_pct"], t["valid_pct"], t["tokens_per_question"],
          t["cost_rs_standalone"], t["cost_rs_per_question"], t["escalation_rate_pct"], t.get("catfish_runs"), t.get("catfish_helped"),
          t.get("catfish_hurt"), t.get("escalation_reasons"), t.get("agreement"))
print("== mcnemar")
for m in ev["mcnemar"]:
    print(m["dataset"], m["a"], "vs", m["b"], m["a_right_b_wrong"], m["b_right_a_wrong"], round(m["p_exact_mcnemar"], 4))
print("== translation control")
for m in ev["translation_control"]:
    print(m["a"], "vs", m["b"], m["a_right_b_wrong"], m["b_right_a_wrong"], round(m["p_exact_mcnemar"], 4))
print("== subject split", json.dumps(ev["subject_split"]))
print("== spend (main evaluation)", ev["total_spend_rs_all_calls"], ev["real_api_calls"])
print("== old vs new MedQA")
for k, v in ov["old_runs"].items():
    print(k, v)
for p in ov["paired"]:
    if p["new_mode"] == "full_norag":
        print(p["old_run"], p["questions"], p["new_correct"], p["old_correct"], p["new_right_old_wrong"], p["old_right_new_wrong"], round(p["p_exact_mcnemar"], 4))
print("new tokens/q", ov["new_tokens_per_question_medqa"])
print("== Hindi, earlier set (D26)")
h = ov["hindi_same_questions"]
for k, v in h["runs"].items():
    print(k, v)
for p in h["paired"]:
    if p["new_mode"] == "full_norag":
        print(p["form"], p["old_run"], p["questions"], p["new_correct"], p["old_correct"], p["new_right_old_wrong"], p["old_right_new_wrong"], round(p["p_exact_mcnemar"], 4), p["old_tokens_per_question"])
print({k: v for k, v in h.items() if k not in ("runs", "paired")})
# ledger total
tot, n = 0.0, 0
for line in (R / "runs/calls.jsonl").read_text().splitlines():
    if not line.strip():
        continue
    c = json.loads(line)
    for key in ("cost_rs", "cost"):
        if key in c and c[key] is not None:
            tot += float(c[key]); n += 1; break
print("== ledger now: calls with cost", n, "total Rs", round(tot, 2))
print("== earlier Hindi set: voting effect (adaptive vs its own stage 1), per question")
import ast
for form, stamp in (("hi2en", "20261208T115231Z"), ("hi", "20261208T162001Z")):
    rows = [json.loads(l) for l in (R / f"runs/{stamp}_medmcqa_oldset_test_{form}_adaptive_t0.92/results.jsonl").read_text().splitlines() if l.strip()]
    fixed = broke = 0
    for r in rows:
        agents = r["agents"] if isinstance(r["agents"], list) else ast.literal_eval(r["agents"])
        s1 = agents[0]
        s1_right = bool(s1.get("valid")) and s1.get("answer") == r["gold"]
        if r["correct"] and not s1_right: fixed += 1
        if s1_right and not r["correct"]: broke += 1
    s = json.loads((R / f"runs/{stamp}_medmcqa_oldset_test_{form}_full_norag_t0.92/summary.json").read_text())
    print(form, "voting fixed", fixed, "broke", broke, "| full_norag esc%", s["escalation_rate_pct"], "catfish runs", s["catfish_runs"], "helped", s["catfish_helped"], "hurt", s["catfish_hurt"])
print("== same 40 MedQA questions", ov["same_40_medqa"])
