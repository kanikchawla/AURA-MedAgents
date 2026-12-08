"""Evaluate all completed test runs. Reads only runs/*/ (config, results, summary); never writes there.

Usage:  .venv/bin/python scripts/evaluate.py

Writes (regenerated from the logs on every call, deterministic):
  results/evaluation.json   every number below, machine-readable
  results/results_table.md  main table, McNemar tests, translation control, subject split
  results/figures/*.png     accuracy with 95% CI, accuracy vs cost, escalation breakdown, dental split

Run selection: for each (test dataset, mode) the FIRST complete, non-mock run whose code hash
equals the frozen hash (later complete runs of the same pair are duplicates, see D23). One derived row: on medmcqa_test_hi2en there is no separate s105low run,
so "s105low (stage 1)" is read from the stage-1 call of the adaptive run (same model, prompt and
settings as the s105low baseline); it is marked derived.
Statistics: Wilson 95% interval for accuracy; exact two-sided McNemar test (binomial on the
discordant pairs) on question-level correctness, paired by question id.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS, OUT = ROOT / "runs", ROOT / "results"
SINGLE = ["s105low", "sarvam105", "s105conv"]
MULTI = ["adaptive", "full_norag", "rag", "full"]
LABEL = {"s105low": "Sarvam-105B low (stage 1 alone)", "sarvam105": "Sarvam-105B medium",
         "s105conv": "Sarvam-105B-conversations", "adaptive": "adaptive (escalation + vote)",
         "full_norag": "full_norag (+ Catfish)", "rag": "rag (adaptive + RAG)", "full": "full (+ Catfish + RAG)"}
DATASET = {"medqa_test": "MedQA-USMLE, English (150)", "medmcqa_test_hi2en": "MedMCQA, Hindi→English (150)",
           "medmcqa_test_hi": "MedMCQA, direct Hindi (150)",
           "medmcqa_test_en": "MedMCQA, original English (150, control)"}
MAIN = ("medqa_test", "medmcqa_test_hi2en", "medmcqa_test_hi")


def src_id(qid: str) -> str:
    return qid.removesuffix("-hi2en").removesuffix("-hi")
Z = 1.959963984540054


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def wilson(k: int, n: int) -> tuple[float, float]:
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return round(100 * (c - h), 2), round(100 * (c + h), 2)


def fmt_p(p: float) -> str:
    return "< 0.0001" if p < 0.0001 else f"{p:.4f}"


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def select_runs() -> dict[tuple[str, str], Path]:
    frozen = json.loads((ROOT / "config" / "code_freeze.json").read_text())["code_sha256"]
    chosen: dict[tuple[str, str], Path] = {}
    for cfg_path in sorted(RUNS.glob("*/config.json")):
        cfg = json.loads(cfg_path.read_text())
        d = cfg_path.parent
        if "_test" not in cfg["dataset"] or cfg.get("mock") or cfg["code_sha256"] != frozen:
            continue
        s = d / "summary.json"
        if not s.exists() or not json.loads(s.read_text()).get("complete"):
            continue
        chosen.setdefault((cfg["dataset"], cfg["mode"]), d)  # sorted by folder name = UTC stamp -> first wins
    return chosen


def stage1_rows(adaptive_rows: list[dict]) -> list[dict]:
    """Derive s105low baseline rows from the adaptive run's stage-1 call."""
    out = []
    for r in adaptive_rows:
        a, c = r["agents"][0], r["calls"][0]
        assert a["model"] == "s105low" and c["model"] == "s105low"
        out.append({"id": r["id"], "gold": r["gold"], "prediction": a["answer"], "correct": a["answer"] == r["gold"],
                    "escalated": False, "catfish": False, "calls": [c]})
    return out


def metrics(rows: list[dict], summary: dict | None) -> dict:
    n, k = len(rows), sum(r["correct"] for r in rows)
    calls = [c for r in rows for c in r["calls"]]
    cost = sum(c.get("cost_rs") or 0 for c in calls)
    tok = sum((c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0) for c in calls)
    lo, hi = wilson(k, n)
    m = {"questions": n, "correct": k, "accuracy_pct": round(100 * k / n, 2), "ci95_pct": [lo, hi],
         "valid_pct": round(100 * sum(r["prediction"] is not None for r in rows) / n, 2),
         "unparsed": sum(r["prediction"] is None for r in rows),
         "calls_per_question": round(len(calls) / n, 2), "tokens_per_question": round(tok / n, 1),
         "cost_rs_standalone": round(cost, 2), "cost_rs_per_question": round(cost / n, 4),
         "escalation_rate_pct": round(100 * sum(r["escalated"] for r in rows) / n, 2),
         "catfish_rate_pct": round(100 * sum(r["catfish"] for r in rows) / n, 2)}
    if summary:
        m.update(catfish_runs=summary.get("catfish_runs"), catfish_helped=summary.get("catfish_helped"),
                 catfish_hurt=summary.get("catfish_hurt"), catfish_invalid=summary.get("catfish_invalid"),
                 agreement=summary.get("agreement"), escalation_reasons=summary.get("escalation_reasons"))
    return m


def paired(a: list[dict], b: list[dict], key=lambda i: i) -> dict:
    A = {key(r["id"]): r["correct"] for r in a}
    B = {key(r["id"]): r["correct"] for r in b}
    assert A.keys() == B.keys(), "runs cover different questions"
    win = sum(A[q] and not B[q] for q in A)
    loss = sum(B[q] and not A[q] for q in A)
    return {"a_right_b_wrong": win, "b_right_a_wrong": loss, "p_exact_mcnemar": mcnemar_exact(win, loss)}


def main() -> int:
    chosen = select_runs()
    rows, summ, runs = {}, {}, {}
    for key, d in chosen.items():
        rows[key] = read_jsonl(d / "results.jsonl")
        summ[key] = json.loads((d / "summary.json").read_text())
        runs[key] = str(d.relative_to(ROOT))
    for ds in DATASET:
        if (ds, "adaptive") in rows and (ds, "s105low") not in rows:
            rows[(ds, "s105low")] = stage1_rows(rows[(ds, "adaptive")])
            summ[(ds, "s105low")] = None
            runs[(ds, "s105low")] = "derived: stage 1 of " + runs[(ds, "adaptive")]

    table = []
    for ds in DATASET:
        for mode in SINGLE + MULTI:
            if (ds, mode) in rows:
                table.append({"dataset": ds, "mode": mode, "run": runs[(ds, mode)],
                              **metrics(rows[(ds, mode)], summ[(ds, mode)])})

    tests = []
    for ds in MAIN:
        pairs = [(m, s) for m in MULTI for s in SINGLE] + [("rag", "adaptive"), ("full", "full_norag"),
                                                            ("full_norag", "adaptive")]
        for a, b in pairs:
            if (ds, a) in rows and (ds, b) in rows:
                tests.append({"dataset": ds, "a": a, "b": b, **paired(rows[(ds, a)], rows[(ds, b)])})

    translation = []
    for (da, ma), (db, mb) in [(("medmcqa_test_en", "sarvam105"), ("medmcqa_test_hi2en", "sarvam105")),
                               (("medmcqa_test_en", "sarvam105"), ("medmcqa_test_hi", "sarvam105")),
                               (("medmcqa_test_hi", "sarvam105"), ("medmcqa_test_hi2en", "sarvam105")),
                               (("medmcqa_test_hi", "s105low"), ("medmcqa_test_hi2en", "s105low")),
                               (("medmcqa_test_hi", "full_norag"), ("medmcqa_test_hi2en", "full_norag"))]:
        if (da, ma) in rows and (db, mb) in rows:
            translation.append({"a": f"{da}:{ma}", "b": f"{db}:{mb}",
                                **paired(rows[(da, ma)], rows[(db, mb)], key=src_id)})

    src = {r["question_id"]: r for r in read_jsonl(ROOT / "data" / "medmcqa_test_en.jsonl")}
    subject = {}
    for (ds, mode), rr in rows.items():
        if ds.startswith("medmcqa"):
            g = Counter()
            for r in rr:
                grp = "dental" if src[src_id(r["id"])].get("subject_name") == "Dental" else "other"
                g[(grp, "n")] += 1
                g[(grp, "k")] += r["correct"]
            subject[f"{ds}:{mode}"] = {grp: {"correct": g[(grp, "k")], "questions": g[(grp, "n")]}
                                       for grp in ("dental", "other")}

    ledger = read_jsonl(RUNS / "calls.jsonl")
    spend = round(sum(c.get("cost_rs") or 0 for c in ledger), 2)
    ev = {"runs": {f"{k[0]}:{k[1]}": v for k, v in runs.items()}, "table": table, "mcnemar": tests,
          "translation_control": translation, "subject_split": subject,
          "total_spend_rs_all_calls": spend, "real_api_calls": len(ledger)}
    OUT.mkdir(exist_ok=True)
    (OUT / "evaluation.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n")
    write_markdown(ev)
    figures(ev)
    print((OUT / "results_table.md").read_text())
    return 0


def write_markdown(ev: dict) -> None:
    L = ["# Results (generated by scripts/evaluate.py from runs/; do not edit by hand)", ""]
    for ds, name in DATASET.items():
        rows = [t for t in ev["table"] if t["dataset"] == ds]
        if not rows:
            continue
        L += [f"## {name}", "",
              "| Mode | Correct | Accuracy % [95% CI] | Valid % | Calls/q | Tokens/q | Cost Rs (150 q) | Escalated % | Catfish % | Catfish helped / hurt |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for t in rows:
            cf = (f"{t['catfish_helped']} / {t['catfish_hurt']}" if t.get("catfish_runs") else "-")
            derived = " *" if t["run"].startswith("derived") else ""
            L.append(f"| {LABEL[t['mode']]}{derived} | {t['correct']}/{t['questions']} | {t['accuracy_pct']:.1f} "
                     f"[{t['ci95_pct'][0]:.1f}, {t['ci95_pct'][1]:.1f}] | {t['valid_pct']:.1f} | {t['calls_per_question']} "
                     f"| {t['tokens_per_question']:.0f} | {t['cost_rs_standalone']:.2f} | {t['escalation_rate_pct']:.1f} "
                     f"| {t['catfish_rate_pct']:.1f} | {cf} |")
        if any(t["run"].startswith("derived") for t in rows):
            L += ["", "\\* derived from the stage-1 call of the adaptive run (no separate run)."]
        L.append("")
    L += ["Cost is standalone: every call the mode needs, including calls reused from the cache.", "",
          "## Paired comparisons (exact McNemar, two-sided)", "",
          "| Dataset | A | B | A right, B wrong | B right, A wrong | p |", "|---|---|---|---|---|---|"]
    for t in ev["mcnemar"]:
        L.append(f"| {t['dataset']} | {t['a']} | {t['b']} | {t['a_right_b_wrong']} | {t['b_right_a_wrong']} "
                 f"| {fmt_p(t['p_exact_mcnemar'])} |")
    if ev["translation_control"]:
        L += ["", "## Input language (same 150 MedMCQA questions, paired by source question)", "",
              "| A | B | A right, B wrong | B right, A wrong | p |", "|---|---|---|---|---|"]
        for t in ev["translation_control"]:
            L.append(f"| {t['a']} | {t['b']} | {t['a_right_b_wrong']} | {t['b_right_a_wrong']} "
                     f"| {fmt_p(t['p_exact_mcnemar'])} |")
    L += ["", "## MedMCQA by subject group", "", "| Run | Dental | Other |", "|---|---|---|"]
    for k, v in ev["subject_split"].items():
        L.append(f"| {k} | {v['dental']['correct']}/{v['dental']['questions']} | {v['other']['correct']}/{v['other']['questions']} |")
    L += ["", f"Total spend over all {ev['real_api_calls']} real API calls (pings, dev and test): "
          f"Rs {ev['total_spend_rs_all_calls']:.2f} (provisional prices, config/prices.json).", ""]
    (OUT / "results_table.md").write_text("\n".join(L))


def figures(ev: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    BLUE, ORANGE, AQUA, GRAY, INK, MUTED = "#257de0", "#f47230", "#00b894", "#8a8a8a", "#1f1f1f", "#6b6b6b"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cfcfcf", "axes.labelcolor": INK, "xtick.color": MUTED,
                         "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                         "svg.fonttype": "none"})
    figdir = OUT / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    T = ev["table"]

    def style(ax):
        ax.grid(axis="x", color="#ececec", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)

    # 1. Accuracy with 95% CI
    panels = [("medqa_test", None), ("medmcqa_test_hi2en", "medmcqa_test_en"), ("medmcqa_test_hi", None)]
    fig, axes = plt.subplots(1, 3, figsize=(17, 4.8), sharex=True)
    for ax, (ds, ctrl) in zip(axes, panels):
        rows = [t for t in T if t["dataset"] == ds] + [t for t in T if ctrl and t["dataset"] == ctrl]
        for i, t in enumerate(rows[::-1]):
            is_ctrl = t["dataset"] == ctrl
            col = GRAY if is_ctrl else (BLUE if t["mode"] in SINGLE else ORANGE)
            lo, hi = t["ci95_pct"]
            ax.plot([lo, hi], [i, i], color=col, linewidth=2, solid_capstyle="round")
            ax.plot(t["accuracy_pct"], i, "o", color=col, markersize=8, markeredgecolor="white", markeredgewidth=2)
            ax.text(hi + 0.8, i, f"{t['accuracy_pct']:.1f}", va="center", color=INK, fontsize=9)
        names = [(LABEL[t["mode"]] + (" — original English" if t["dataset"] == ctrl else "")) for t in rows[::-1]]
        ax.set_yticks(range(len(rows)), names)
        ax.set_title(DATASET[ds], loc="left", fontsize=11, color=INK)
        ax.set_xlim(55, 100)
        ax.set_xlabel("Accuracy % (dot) with 95% Wilson interval")
        style(ax)
    h = [plt.Line2D([], [], color=c, marker="o", linewidth=2, label=l)
         for c, l in ((BLUE, "single model"), (ORANGE, "multi-agent"), (GRAY, "control (no translation)"))]
    fig.legend(handles=h, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(figdir / "accuracy_ci.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 2. Accuracy vs cost (near-identical points share one label)
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.4), sharey=True)
    for ax, ds in zip(axes, MAIN):
        pts = sorted((t for t in T if t["dataset"] == ds), key=lambda t: t["cost_rs_standalone"])
        clusters: list[list[dict]] = []
        for t in pts:
            ax.plot(t["cost_rs_standalone"], t["accuracy_pct"], "o", color=BLUE if t["mode"] in SINGLE else ORANGE,
                    markersize=8, markeredgecolor="white", markeredgewidth=2)
            c = next((c for c in clusters if abs(c[-1]["cost_rs_standalone"] - t["cost_rs_standalone"]) < 1.5
                      and abs(c[-1]["accuracy_pct"] - t["accuracy_pct"]) < 1.0), None)
            (c.append(t) if c else clusters.append([t]))
        for i, c in enumerate(clusters):
            x = sum(t["cost_rs_standalone"] for t in c) / len(c)
            y = sum(t["accuracy_pct"] for t in c) / len(c)
            ax.annotate(" / ".join(t["mode"] for t in c), (x, y), xytext=(0, 10 if i % 2 == 0 else -16),
                        textcoords="offset points", ha="center", fontsize=8.5, color=INK)
        ax.set_title(DATASET[ds], loc="left", fontsize=11, color=INK)
        ax.set_xlabel("Cost for 150 questions, Rs (standalone)")
        ax.grid(color="#ececec", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        ax.set_xlim(0, 33)
        ax.set_ylim(60, 95)
    axes[0].set_ylabel("Accuracy %")
    h = [plt.Line2D([], [], color=c, marker="o", linestyle="", label=l) for c, l in ((BLUE, "single model"), (ORANGE, "multi-agent"))]
    fig.legend(handles=h, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.01))
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(figdir / "accuracy_vs_cost.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 3. Where questions end in full_norag
    fig, ax = plt.subplots(figsize=(9, 3.2))
    segs = [("Stage 1 confident (no escalation)", BLUE), ("Escalated, all 3 agree", AQUA),
            ("Escalated, disagree / failed → Catfish", ORANGE)]
    dss = [ds for ds in ("medmcqa_test_hi", "medmcqa_test_hi2en", "medqa_test") if any(t["dataset"] == ds and t["mode"] == "full_norag" for t in T)]
    for i, ds in enumerate(dss):
        t = next(t for t in T if t["dataset"] == ds and t["mode"] == "full_norag")
        n, ag = t["questions"], t.get("agreement") or {}
        vals = [n - sum(ag.values()), ag.get("all_agree", 0), ag.get("disagree", 0) + ag.get("agent_failed", 0)]
        left = 0
        for (lab, col), v in zip(segs, vals):
            ax.barh(i, v, left=left, color=col, edgecolor="white", linewidth=2, height=0.55)
            if v >= 8:
                ax.text(left + v / 2, i, str(v), ha="center", va="center", color="white", fontsize=9, fontweight="bold")
            left += v
    ax.set_yticks(range(len(dss)), [DATASET[d] for d in dss])
    ax.set_xlabel("Questions (full_norag run)")
    style(ax)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c, label=l) for l, c in segs], loc="upper center",
              bbox_to_anchor=(0.5, -0.32), ncol=3, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(figdir / "escalation_breakdown.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 4. MedMCQA dental vs other
    keys = [("medmcqa_test_en:sarvam105", "105B medium, original English", GRAY),
            ("medmcqa_test_hi2en:sarvam105", "105B medium, Hindi→English", BLUE),
            ("medmcqa_test_hi:sarvam105", "105B medium, direct Hindi", AQUA),
            ("medmcqa_test_hi:full_norag", "full_norag, direct Hindi", ORANGE)]
    keys = [k for k in keys if k[0] in ev["subject_split"]]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for gi, grp in enumerate(("other", "dental")):
        for j, (k, lab, col) in enumerate(keys):
            v = ev["subject_split"][k][grp]
            acc = 100 * v["correct"] / v["questions"]
            y = gi * (len(keys) + 1) + j
            ax.barh(y, acc, color=col, height=0.8, edgecolor="white", linewidth=2)
            ax.text(acc + 1, y, f"{acc:.0f}% ({v['correct']}/{v['questions']})", va="center", fontsize=8.5, color=INK)
    ax.set_yticks([(len(keys) - 1) / 2, (len(keys) + 1) + (len(keys) - 1) / 2], ["Non-dental subjects", "Dental"])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Accuracy % on MedMCQA test")
    style(ax)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c, label=l) for _, l, c in keys], loc="upper center",
              bbox_to_anchor=(0.5, -0.25), ncol=2, frameon=False, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(figdir / "medmcqa_subject_split.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    sys.exit(main())
