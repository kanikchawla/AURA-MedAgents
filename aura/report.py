"""Per-run summary computed only from a run's results.jsonl (never typed in by hand)."""
from __future__ import annotations

from collections import Counter


def _sum(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) if xs else 0


def summarize(mode: str, rows: list[dict]) -> dict:
    n = len(rows)
    calls = [c for r in rows for c in r["calls"]]
    real = [c for c in calls if not c["cache_hit"]]
    esc = [r for r in rows if r["escalated"]]
    cat = [r for r in rows if r["catfish"]]
    helped = sum(1 for r in cat if r["catfish_valid"] and r["vote_answer"] != r["gold"] and r["prediction"] == r["gold"])
    hurt = sum(1 for r in cat if r["catfish_valid"] and r["vote_answer"] == r["gold"] and r["prediction"] != r["gold"])
    correct = sum(r["correct"] for r in rows)
    return {
        "mode": mode, "questions": n, "correct": correct,
        "accuracy_pct": round(100 * correct / n, 2) if n else None,
        "final_valid_pct": round(100 * sum(r["prediction"] is not None for r in rows) / n, 2) if n else None,
        "final_unparsed": sum(r["prediction"] is None for r in rows),
        "agent_calls": len(calls),
        "agent_replies_unparsed": sum(c["parse_method"] == "unparsed" for c in calls),
        "parse_methods": dict(Counter(c["parse_method"] for c in calls)),
        "finish_reasons": dict(Counter(str(c["finish_reason"]) for c in calls)),
        "empty_replies": sum(bool(c["empty"]) for c in calls),
        "length_cutoffs": sum(bool(c["length_cutoff"]) for c in calls),
        "failed_calls": sum(not c["ok"] for c in calls),
        "calls_per_question": round(len(calls) / n, 3) if n else None,
        "tokens_per_question": round(_sum((c["prompt_tokens"] or 0) + (c["completion_tokens"] or 0) for c in calls) / n, 1) if n else None,
        "reasoning_tokens_per_question": round(_sum(c["reasoning_tokens"] for c in calls) / n, 1) if n else None,
        "calls_missing_usage": sum(c["ok"] and c["prompt_tokens"] is None for c in calls),
        "cost_rs_standalone": round(_sum(c["cost_rs"] for c in calls), 4),
        "cost_rs_new_this_run": round(_sum(c["cost_rs"] for c in real), 4),
        "real_calls_this_run": len(real), "cache_hits": len(calls) - len(real),
        "model_seconds_per_question": round(_sum(c["seconds"] for c in calls) / n, 2) if n else None,
        "escalations": len(esc), "escalation_rate_pct": round(100 * len(esc) / n, 2) if n else None,
        "escalation_reasons": dict(Counter(r["escalation_reason"] for r in esc)),
        "agreement": dict(Counter(r["agreement"] for r in esc)),
        "catfish_runs": len(cat), "catfish_rate_pct": round(100 * len(cat) / n, 2) if n else None,
        "catfish_invalid": sum(r["catfish_valid"] is False for r in cat),
        "catfish_helped": helped, "catfish_hurt": hurt,
    }
