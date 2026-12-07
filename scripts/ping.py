"""Phase-0 availability check: one tiny call per model, plus a free model listing.

Usage:  .venv/bin/python scripts/ping.py

Reads keys from the environment (a git-ignored .env is loaded into it first).
Never prints keys. Each run writes a new folder runs/ping_<UTC timestamp>/ with ping.jsonl.
Spend per run: a few hundred tokens per model (well under Rs 1 in total).
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False)

SARVAM_BASE_URL = "https://api.sarvam.ai/v1"
PROMPT = 'Answer this multiple-choice question. 2 + 2 = ? Options: A) 3  B) 4  C) 5  D) 6. Return only JSON: {"answer": "<letter>", "confidence": <0..1>}'


def secrets() -> list[str]:
    return [v for v in (os.getenv("SARVAM_API_KEY"), os.getenv("KRUTRIM_API_KEY"), os.getenv("HF_TOKEN")) if v]


def redact(text: str) -> str:
    for s in secrets():
        text = text.replace(s, "[REDACTED]")
    return text


def error_info(e: Exception) -> dict:
    body = getattr(e, "body", None)
    msg = body.get("message") if isinstance(body, dict) else None
    if msg is None and isinstance(body, dict) and isinstance(body.get("error"), dict):
        msg = body["error"].get("message")
    return {"error_type": type(e).__name__, "status_code": getattr(e, "status_code", None),
            "message": redact(str(msg))[:300] if msg else None}


def list_models(client) -> dict:
    try:
        return {"models": sorted(m.id for m in client.models.list().data)}
    except Exception as e:  # listing is optional; many providers don't support it
        return {"models": None, **error_info(e)}


def ping(client, model: str, extra_body: dict | None) -> dict:
    rec = {"model": model, "max_tokens": 8192, "extra_body": extra_body}
    t0 = time.perf_counter()
    try:
        r = client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": PROMPT}],
            temperature=0, max_tokens=8192, **({"extra_body": extra_body} if extra_body else {}))
        c = r.choices[0]
        u = r.usage
        details = getattr(u, "completion_tokens_details", None) if u else None
        rec.update(ok=True, finish_reason=c.finish_reason,
                   content=(c.message.content or "")[:300],
                   empty=not (c.message.content or "").strip(),
                   prompt_tokens=getattr(u, "prompt_tokens", None),
                   completion_tokens=getattr(u, "completion_tokens", None),
                   reasoning_tokens=getattr(details, "reasoning_tokens", None) if details else None,
                   returned_model=getattr(r, "model", None))
    except Exception as e:
        rec.update(ok=False, **error_info(e))
    rec["seconds"] = round(time.perf_counter() - t0, 2)
    return rec


def main() -> int:
    from openai import OpenAI

    out = ROOT / "runs" / f"ping_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir(parents=True, exist_ok=False)
    records = []

    sk = os.getenv("SARVAM_API_KEY")
    if sk:
        s = OpenAI(api_key=sk, base_url=SARVAM_BASE_URL, timeout=120, max_retries=0)
        records.append({"provider": "sarvam", "check": "models.list", **list_models(s)})
        models = sys.argv[1:] or ["sarvam-30b", "sarvam-105b"]  # e.g. ping.py sarvam-105b-conversations
        for m in models:
            rec = ping(s, m, {"reasoning_effort": "low"})
            records.append({"provider": "sarvam", "check": "chat", **rec})
            if not rec["ok"] and rec.get("status_code") == 400 and "reasoning" in (rec.get("message") or "").lower():
                records.append({"provider": "sarvam", "check": "chat_no_reasoning_effort", **ping(s, m, None)})
    else:
        records.append({"provider": "sarvam", "check": "skipped", "reason": "SARVAM_API_KEY not set"})

    kk, ku, km = (os.getenv(x) for x in ("KRUTRIM_API_KEY", "KRUTRIM_BASE_URL", "KRUTRIM_MODEL_ID"))
    if kk and ku:
        k = OpenAI(api_key=kk, base_url=ku, timeout=120, max_retries=0)
        records.append({"provider": "krutrim", "check": "models.list", **list_models(k)})
        if km:
            records.append({"provider": "krutrim", "check": "chat", **ping(k, km, None)})
    else:
        records.append({"provider": "krutrim", "check": "skipped",
                        "reason": "KRUTRIM_API_KEY / KRUTRIM_BASE_URL not set"})

    with (out / "ping.jsonl").open("w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for r in records:
        print(json.dumps(r, ensure_ascii=False))
    print("Saved:", out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
