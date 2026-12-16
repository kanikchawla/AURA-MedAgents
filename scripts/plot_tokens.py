"""Accuracy vs tokens per question on MedQA, earlier and new architecture (no API calls; D29)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
old = json.loads((ROOT / "results" / "old_vs_new.json").read_text())["old_runs"]
GREY, ORANGE, INK = "#8a8a8a", "#f47230", "#191919"
pts = []
for key, label, dx, dy, ha in [
    ("sarvam-105b__medqa_en__zeroshot-light__cf-none__s0", "Sarvam, 1 call", -7, -3, "right"),
    ("sarvam-105b__medqa_en__adaptive-light__cf-none__s0", "Sarvam debate*", 0, -13, "center"),
    ("sarvam-105b__medqa_en__adaptive-light__cf-both__s0", "Sarvam debate + critic*", 0, 8, "center"),
    ("claude-haiku-5-5__medqa_en__zeroshot-light__cf-none__s0", "Haiku, 1 call", 0, -13, "center"),
    ("claude-haiku-5-5__medqa_en__adaptive-light__cf-none__s0", "Haiku debate", 0, 8, "center"),
    ("claude-haiku-5-5__medqa_en__adaptive-light__cf-both__s0", "Haiku debate\n+ critic", 0, 8, "center"),
]:
    r = old[key]
    pts.append((r["tokens_per_question"], r["accuracy_pct"], label, dx, dy, ha, GREY, "s", "*" in label))
for run, label, dx, dy, ha in [("s105low", "stage 1 only", -2, 8, "right"), ("full_norag_t0.92", "full system", 7, 3, "left")]:
    s = json.loads((ROOT / "runs" / f"20261207T214327Z_medqa_test_{run}" / "summary.json").read_text())
    pts.append((s["tokens_per_question"], 100 * s["correct"] / s["questions"], label, dx, dy, ha, ORANGE, "o", False))
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "text.color": INK})
fig, ax = plt.subplots(figsize=(3.5, 2.9))
for x, y, label, dx, dy, ha, c, m, hollow in pts:
    ax.plot(x, y, m, ms=7, mec=c if hollow else "white", mfc="white" if hollow else c, mew=1.4, zorder=3)
    ax.annotate(label, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=7)
ax.plot([], [], "s", color=GREY, ms=6, label="earlier system")
ax.plot([], [], "o", color=ORANGE, ms=6, label="AURA-MedAgents")
ax.legend(loc="lower left", frameon=False, fontsize=7.5)
ax.set(xscale="log", xlim=(90, 1.1e6), ylim=(60, 95), xlabel="Tokens per question (log scale)", ylabel="Accuracy (%)")
ax.grid(color="#e8e8e8", lw=0.7)
ax.minorticks_off()
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(pad=0.4)
for p in ("results/figures/accuracy_vs_tokens.png", "paper/figs/accuracy_vs_tokens.png"):
    fig.savefig(ROOT / p, dpi=300)
