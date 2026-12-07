"""Model access: environment-only keys, retries with backoff, a call cache and a spend ledger.

Every real API call is appended once to <runs_root>/calls.jsonl (append-only). That file is both
the call cache (records with cacheable=True are reused across modes, decision D3) and the spend
ledger (total Rs ever spent = sum of cost_rs over all records).
Keys are read only from the environment and are never written anywhere; error messages are
redacted before they are stored.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SARVAM_BASE_URL = "https://api.sarvam.ai/v1"
MAX_TOKENS = 8192
TEMPERATURE = 0.1
MAX_ATTEMPTS = 6
FATAL_STATUSES = {401, 403, 404}


class FatalAPIError(RuntimeError):
    """Auth / permission / not-found: never retried, stops the run."""


class BudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    key: str
    model_id: str
    base_url: str
    api_key_env: str
    extra_body: dict = field(default_factory=dict)


def model_specs() -> dict[str, ModelSpec]:
    """Model table. Krutrim's URL and ID come from the environment (KRUTRIM_BASE_URL, KRUTRIM_MODEL_ID)."""
    # sarvam-30b is deprecated on the API (ping 2026-12-08), so the first answerer is Sarvam-105B at
    # low reasoning effort and the escalation / Catfish agent is Sarvam-105B at medium effort (D18).
    specs = {
        "s105low": ModelSpec("s105low", "sarvam-105b", SARVAM_BASE_URL, "SARVAM_API_KEY",
                             {"reasoning_effort": "low"}),
        "sarvam105": ModelSpec("sarvam105", "sarvam-105b", SARVAM_BASE_URL, "SARVAM_API_KEY",
                               {"reasoning_effort": "medium"}),
        # Non-reasoning chat variant (ping 2026-12-08: 0 reasoning tokens with effort=low).
        "s105conv": ModelSpec("s105conv", "sarvam-105b-conversations", SARVAM_BASE_URL, "SARVAM_API_KEY",
                              {"reasoning_effort": "low"}),
    }
    ku, km = os.getenv("KRUTRIM_BASE_URL"), os.getenv("KRUTRIM_MODEL_ID")
    if ku and km:
        specs["krutrim"] = ModelSpec("krutrim", km, ku, "KRUTRIM_API_KEY")
    return specs


def _secrets() -> list[str]:
    return [v for v in (os.getenv("SARVAM_API_KEY"), os.getenv("KRUTRIM_API_KEY"), os.getenv("HF_TOKEN")) if v and len(v) >= 6]


def redact(text: str) -> str:
    for s in _secrets():
        text = text.replace(s, "[REDACTED]")
    return text


def cache_key(spec: ModelSpec, prompt: str) -> str:
    blob = json.dumps({"model_id": spec.model_id, "base_url": spec.base_url, "prompt": prompt,
                       "max_tokens": MAX_TOKENS, "temperature": TEMPERATURE,
                       "extra_body": spec.extra_body}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def status_of(e: Exception) -> int | None:
    s = getattr(e, "status_code", None)
    if s is None:
        s = getattr(getattr(e, "response", None), "status_code", None)
    return s


def retryable(e: Exception) -> bool:
    s = status_of(e)
    if s is None:  # connection errors and timeouts
        return type(e).__name__ in {"APIConnectionError", "APITimeoutError", "ConnectionError",
                                    "TimeoutError", "ReadTimeout", "ConnectTimeout"}
    return s == 429 or s >= 500


def backoff_seconds(attempt: int, e: Exception) -> float:
    headers = getattr(getattr(e, "response", None), "headers", None) or {}
    try:
        ra = float(headers.get("retry-after"))
        if 0 < ra <= 120:
            return ra
    except (TypeError, ValueError):
        pass
    return min(60.0, 2.0 * 2 ** attempt) * (0.75 + 0.5 * random.random())


class OpenAIBackend:
    """One chat-completion request through the OpenAI-compatible SDK (SDK retries disabled)."""

    def __init__(self):
        self._clients = {}

    def _client(self, spec: ModelSpec):
        from openai import OpenAI

        k = (spec.base_url, spec.api_key_env)
        if k not in self._clients:
            key = os.getenv(spec.api_key_env)
            if not key:
                raise FatalAPIError(f"{spec.api_key_env} is not set")
            self._clients[k] = OpenAI(api_key=key, base_url=spec.base_url, timeout=180, max_retries=0)
        return self._clients[k]

    def request(self, spec: ModelSpec, prompt: str) -> dict:
        kw = {"extra_body": spec.extra_body} if spec.extra_body else {}
        r = self._client(spec).chat.completions.create(
            model=spec.model_id, messages=[{"role": "user", "content": prompt}],
            temperature=TEMPERATURE, max_tokens=MAX_TOKENS, **kw)
        u = r.usage
        det = getattr(u, "completion_tokens_details", None) if u else None
        c = r.choices[0] if r.choices else None
        return {"content": (c.message.content if c else None),
                "finish_reason": (c.finish_reason if c else None),
                "prompt_tokens": getattr(u, "prompt_tokens", None),
                "completion_tokens": getattr(u, "completion_tokens", None),
                "reasoning_tokens": getattr(det, "reasoning_tokens", None) if det else None,
                "total_tokens": getattr(u, "total_tokens", None),
                "returned_model": getattr(r, "model", None)}


class Caller:
    """Cached, budget-guarded, retrying model calls."""

    def __init__(self, backend, runs_root: Path, prices: dict, specs: dict[str, ModelSpec],
                 max_spend_rs: float, global_cap_rs: float = 1000.0, sleep=time.sleep):
        self.backend, self.prices, self.specs, self.sleep = backend, prices, specs, sleep
        self.max_spend_rs, self.global_cap_rs = max_spend_rs, global_cap_rs
        self.ledger = runs_root / "calls.jsonl"
        runs_root.mkdir(parents=True, exist_ok=True)
        self.cache: dict[str, dict] = {}
        self.spent_before = 0.0
        if self.ledger.exists():
            for line in self.ledger.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.spent_before += rec.get("cost_rs") or 0.0
                    if rec.get("cacheable") and rec["cache_key"] not in self.cache:
                        self.cache[rec["cache_key"]] = rec
        self.spent_now = 0.0

    def price(self, key: str) -> tuple[float, float]:
        p = self.prices.get(key) or {}
        if p.get("input") is None or p.get("output") is None:
            raise BudgetExceeded(f"no price configured for {key}; refusing a paid call")
        return float(p["input"]), float(p["output"])

    def cost(self, key: str, rec: dict) -> float | None:
        pin, pout = self.price(key)
        if rec.get("prompt_tokens") is None or rec.get("completion_tokens") is None:
            return None
        return (rec["prompt_tokens"] * pin + rec["completion_tokens"] * pout) / 1e6

    def _guard(self, key: str, prompt: str) -> None:
        pin, pout = self.price(key)
        worst = ((len(prompt) / 2) * pin + MAX_TOKENS * pout) / 1e6
        if self.spent_now + worst > self.max_spend_rs:
            raise BudgetExceeded(f"this invocation's cap Rs {self.max_spend_rs} would be exceeded")
        if self.spent_before + self.spent_now + worst > self.global_cap_rs:
            raise BudgetExceeded(f"project cap Rs {self.global_cap_rs} would be exceeded")

    def call(self, key: str, prompt: str) -> tuple[dict, bool]:
        """Return (record, cache_hit). Raises FatalAPIError / BudgetExceeded."""
        spec = self.specs.get(key)
        if spec is None:
            raise FatalAPIError(f"model {key} is not configured")
        ck = cache_key(spec, prompt)
        if ck in self.cache:
            return self.cache[ck], True
        self._guard(key, prompt)
        t0, retries, err, resp = time.perf_counter(), [], None, None
        for attempt in range(MAX_ATTEMPTS):
            try:
                resp = self.backend.request(spec, prompt)
                break
            except Exception as e:  # noqa: BLE001 - classified below
                s = status_of(e)
                if s in FATAL_STATUSES:
                    raise FatalAPIError(f"{spec.key}: HTTP {s} {type(e).__name__}") from None
                err = {"error_type": type(e).__name__, "status_code": s,
                       "message": redact(str(e))[:300]}
                if not retryable(e) or attempt == MAX_ATTEMPTS - 1:
                    break
                retries.append(s)
                self.sleep(backoff_seconds(attempt, e))
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cache_key": ck,
               "model_key": key, "model_id": spec.model_id, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
               "max_tokens": MAX_TOKENS, "temperature": TEMPERATURE, "extra_body": spec.extra_body,
               "attempts": len(retries) + 1, "retry_statuses": retries,
               "seconds": round(time.perf_counter() - t0, 3)}
        if resp is None:
            rec.update(ok=False, error=err, cacheable=False, cost_rs=None)
        else:
            content = resp.get("content")
            rec.update(ok=True, error=None, **resp,
                       empty=not (content or "").strip(),
                       length_cutoff=resp.get("finish_reason") == "length",
                       cacheable=True)
            rec["cost_rs"] = self.cost(key, rec)
            self.spent_now += rec["cost_rs"] or 0.0
            self.cache[ck] = rec
        with self.ledger.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec, False
