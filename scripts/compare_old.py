"""Compare the new architecture with the old MDAgents + Catfish architecture (read-only, no API calls).

Usage:  .venv/bin/python scripts/compare_old.py [--old ../btp_experiments/btp_code]

The old project's MedQA test set holds the same 150 questions as data/medqa_test.jsonl, so runs are
paired by normalised question text and compared with the exact McNemar test. The old MedMCQA set
shares only 5 questions with ours, so MedMCQA is compared at aggregate level only.
Writes results/old_vs_new.json and prints it.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.strip().lower())


def mcnemar(b: int, c: int) -> float:
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def old_runs(old: Path) -> tuple[dict[str, dict[str, bool]], dict[str, float]]:
    """({run name: {old question id: correct}}, {run name: tokens per question}) from the shard files."""
    runs: dict[str, dict[str, bool]] = defaultdict(dict)
    tokens: dict[str, int] = defaultdict(int)
    for f in sorted((old / "results").glob("*__s0__shard*.jsonl")):
        name = f.name.split("__shard")[0]
        for r in read_jsonl(f):
            runs[name][r["id"]] = str(r["correct"]) == "True"
            tokens[name] += int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0)
    return dict(runs), {k: round(tokens[k] / len(runs[k]), 1) for k in runs}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", type=Path, default=ROOT.parent / "btp_experiments" / "btp_code")
    args = ap.parse_args()

    old_q = {r["id"]: norm(r["question"]) for r in read_jsonl(args.old / "data" / "medqa_en" / "test.jsonl")}
    new_q = {r["question_id"]: norm(r["question"]) for r in read_jsonl(ROOT / "data" / "medqa_test.jsonl")}
    text_to_new = {v: k for k, v in new_q.items()}
    assert set(old_q.values()) == set(new_q.values()), "MedQA test sets differ"
    old2new = {oid: text_to_new[t] for oid, t in old_q.items()}

    ev = json.loads((ROOT / "results" / "evaluation.json").read_text())
    new_runs = {}
    for key, folder in ev["runs"].items():
        ds, mode = key.split(":")
        if ds == "medqa_test" and not folder.startswith("derived"):
            new_runs[mode] = {r["id"]: r["correct"] for r in read_jsonl(ROOT / folder / "results.jsonl")}

    olds, old_tok = old_runs(args.old)
    out = {"medqa_same_questions": True, "old_runs": {}, "paired": []}
    for name, res in sorted(olds.items()):
        out["old_runs"][name] = {"questions": len(res), "correct": sum(res.values()),
                                 "accuracy_pct": round(100 * sum(res.values()) / len(res), 2),
                                 "tokens_per_question": old_tok[name]}
    # the old Sarvam multi-agent runs used the first 40 questions: score every run on that subset
    sub = list(olds["sarvam-105b__medqa_en__adaptive-light__cf-none__s0"])
    out["same_40_medqa"] = {"questions": len(sub)}
    for name in ("sarvam-105b__medqa_en__zeroshot-light__cf-none__s0", "sarvam-105b__medqa_en__adaptive-light__cf-none__s0",
                 "sarvam-105b__medqa_en__adaptive-light__cf-both__s0"):
        out["same_40_medqa"]["old:" + name] = sum(olds[name][i] for i in sub)
    for mode in ("s105low", "sarvam105", "adaptive", "full_norag"):
        out["same_40_medqa"]["new:" + mode] = sum(new_runs[mode][old2new[i]] for i in sub)
    for name, res in sorted(olds.items()):
        if "__medqa_en__" not in name:
            continue
        for mode in ("s105low", "sarvam105", "adaptive", "full_norag"):
            new = new_runs[mode]
            ids = list(res)
            a = [new[old2new[i]] for i in ids]
            b = [res[i] for i in ids]
            win = sum(x and not y for x, y in zip(a, b))
            loss = sum(y and not x for x, y in zip(a, b))
            out["paired"].append({"old_run": name, "new_mode": mode, "questions": len(ids),
                                  "new_correct": sum(a), "old_correct": sum(b),
                                  "new_right_old_wrong": win, "old_right_new_wrong": loss,
                                  "p_exact_mcnemar": round(mcnemar(win, loss), 6)})
    new_tok = {t["mode"]: t["tokens_per_question"] for t in ev["table"] if t["dataset"] == "medqa_test"}
    out["new_tokens_per_question_medqa"] = new_tok
    out["hindi_same_questions"] = hindi(args.old, olds, old_tok)
    figure(out, new_tok)
    (ROOT / "results" / "old_vs_new.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


def hindi(old: Path, olds: dict, old_tok: dict) -> dict:
    """New system on the earlier Hindi test set (data/medmcqa_oldset_test_*.jsonl, D26), paired by question."""
    out = {"runs": {}, "paired": []}
    forms = {"hi2en": "medmcqa_hi_tt", "hi": "medmcqa_hi_native"}
    for suffix, old_name in forms.items():
        new = {}
        for mode in ("adaptive", "full_norag"):
            folders = sorted(f for f in (ROOT / "runs").glob(f"*_medmcqa_oldset_test_{suffix}_{mode}_t0.92")
                             if json.loads((f / "summary.json").read_text()).get("complete"))
            if not folders:
                continue
            f = folders[0]
            rows = read_jsonl(f / "results.jsonl")
            src = lambda r: r["id"].rsplit("-", 1)[0]
            new[mode] = {src(r): r["correct"] for r in rows}
            summ = json.loads((f / "summary.json").read_text())
            out["runs"][f"{suffix}:{mode}"] = {"run": str(f.relative_to(ROOT)), "correct": summ["correct"],
                                              "questions": summ["questions"], "accuracy_pct": summ["accuracy_pct"],
                                              "tokens_per_question": summ["tokens_per_question"],
                                              "cost_rs_standalone": summ["cost_rs_standalone"]}
            if mode == "adaptive":  # stage 1 alone = the first agent of every adaptive row
                new["s105low"] = {src(r): r["agents"][0]["valid"] and r["agents"][0]["answer"] == r["gold"] for r in rows}
                out["runs"][f"{suffix}:s105low"] = {"derived_from": str(f.relative_to(ROOT)),
                                                   "correct": sum(new["s105low"].values()), "questions": len(rows)}
        for name, res in sorted(olds.items()):
            if f"__{old_name}__" not in name:
                continue
            for mode, nres in new.items():
                ids = list(res)
                a = [nres[i] for i in ids]
                b = [res[i] for i in ids]
                win = sum(x and not y for x, y in zip(a, b))
                loss = sum(y and not x for x, y in zip(a, b))
                out["paired"].append({"form": suffix, "old_run": name, "new_mode": mode, "questions": len(ids),
                                      "new_correct": sum(a), "old_correct": sum(b),
                                      "new_right_old_wrong": win, "old_right_new_wrong": loss,
                                      "p_exact_mcnemar": round(mcnemar(win, loss), 6),
                                      "old_tokens_per_question": old_tok[name]})
    return out


def figure(out: dict, new_tok: dict) -> None:
    """Accuracy on all 150 MedQA test questions wherever the old run covered them.

    The old Sarvam MDAgents runs stopped at the first 40 questions, so those two bars are hatched
    and labelled with their own denominator."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    OLD, NEW, INK = "#8a8a8a", "#f47230", "#1f1f1f"
    runs = out["old_runs"]
    ev = {t["mode"]: t for t in json.loads((ROOT / "results" / "evaluation.json").read_text())["table"]
          if t["dataset"] == "medqa_test"}
    def old(label, name):
        r = runs[name]
        return (label, r["correct"], r["questions"], OLD, r["tokens_per_question"])
    s, h = "sarvam-105b__medqa_en__", "claude-haiku-5-5__medqa_en__"
    items = [old("Old Sarvam: zero-shot", s + "zeroshot-light__cf-none__s0"),
             old("Old Sarvam: MDAgents", s + "adaptive-light__cf-none__s0"),
             old("Old Sarvam: MDAgents + Catfish", s + "adaptive-light__cf-both__s0"),
             old("Old Haiku: zero-shot", h + "zeroshot-light__cf-none__s0"),
             old("Old Haiku: MDAgents", h + "adaptive-light__cf-none__s0"),
             old("Old Haiku: MDAgents + Catfish", h + "adaptive-light__cf-both__s0")]
    for mode, lab in (("s105low", "New: Sarvam-105B low (stage 1)"), ("adaptive", "New: adaptive"),
                      ("full_norag", "New: full_norag (+ Catfish)")):
        items.append((lab, ev[mode]["correct"], ev[mode]["questions"], NEW, new_tok[mode]))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"width_ratios": [1.15, 1]})
    for i, (lab, k, n, col, tok) in enumerate(items[::-1]):
        hatch = "///" if n != 150 else None
        a1.barh(i, 100 * k / n, color=col, height=0.6, edgecolor="white", linewidth=2, hatch=hatch)
        a1.text(100 * k / n + 1, i, f"{100 * k / n:.1f}% ({k}/{n})", va="center", fontsize=8.5, color=INK)
        a2.barh(i, tok, color=col, height=0.6, edgecolor="white", linewidth=2, hatch=hatch)
        a2.text(tok * 1.08, i, f"{tok:,.0f}", va="center", fontsize=8.5, color=INK)
    for ax in (a1, a2):
        ax.set_yticks(range(len(items)), [x[0] for x in items[::-1]])
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(length=0)
        ax.grid(axis="x", color="#ececec")
        ax.set_axisbelow(True)
    a2.set_yticklabels([])
    a1.set_xlim(0, 118)
    a1.set_xlabel("Accuracy on the 150 MedQA test questions\n(hatched: the old run covered only the first 40)")
    a2.set_xscale("log")
    a2.set_xlim(300, 2e6)
    a2.set_xlabel("Tokens per question on MedQA\n(log scale)")
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "figures" / "old_vs_new.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
