"""Parse a model reply into answer / confidence / explanation / evidence_ids.

Order (the method used is recorded on every result):
  1. "json"         strict json.loads of the reply (code fences stripped)
  2. "json_span"    json.loads of the text from the first "{" to the last "}"
  3. "regex_key"    regex for an  "answer": "X"  /  answer is X  pattern
  4. "regex_lone"   the whole reply is a lone letter such as  B  /  B.  /  (B)
  5. "unparsed"     nothing usable; answer is None
Confidence outside [0, 1] but within (1, 100] is read as a percentage and rescaled (flagged).
"""
from __future__ import annotations

import json
import math
import re

LETTERS = ("A", "B", "C", "D")
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_ANSWER_VALUE = re.compile(r"^\s*\(?\s*(?:option\s+)?([ABCD])\s*\)?\s*(?:[.:)\-]|$)", re.IGNORECASE)
_ANSWER_KEY = re.compile(r"""["']?answer["']?\s*(?:[:=]|is)\s*["'(]?\s*([ABCD])\b""", re.IGNORECASE)
_CONF_KEY = re.compile(r"""["']?confidence["']?\s*[:=]\s*["']?([0-9]*\.?[0-9]+)\s*(%?)""", re.IGNORECASE)
_LONE = re.compile(r"^\s*\(?([ABCD])\)?\.?\s*$", re.IGNORECASE)


def _answer(value) -> str | None:
    if value is None:
        return None
    m = _ANSWER_VALUE.match(str(value))
    return m.group(1).upper() if m else None


def _confidence(value, percent_sign: bool = False) -> tuple[float | None, bool]:
    try:
        c = float(str(value).strip().rstrip("%"))
    except (TypeError, ValueError):
        return None, False
    if not math.isfinite(c):
        return None, False
    if percent_sign or 1 < c <= 100:
        return c / 100, True
    if 0 <= c <= 1:
        return c, False
    return None, False


def _from_obj(obj, allowed_ids: set[str]) -> dict | None:
    if not isinstance(obj, dict):
        return None
    lower = {str(k).lower(): v for k, v in obj.items()}
    answer = _answer(lower.get("answer"))
    if answer is None:
        return None
    conf, rescaled = _confidence(lower.get("confidence"))
    exp = lower.get("explanation")
    ids = lower.get("evidence_ids", [])
    ids = [i for i in ids if isinstance(i, str) and i in allowed_ids] if isinstance(ids, list) else []
    return {"answer": answer, "confidence": conf, "confidence_rescaled": rescaled,
            "explanation": exp.strip() if isinstance(exp, str) else "", "evidence_ids": ids}


def parse_reply(text: str | None, allowed_ids: set[str] | frozenset = frozenset()) -> dict:
    empty = {"answer": None, "confidence": None, "confidence_rescaled": False,
             "explanation": "", "evidence_ids": [], "method": "unparsed"}
    if not text or not text.strip():
        return empty
    body = _FENCE.sub("", text.strip()).strip()
    try:
        r = _from_obj(json.loads(body), allowed_ids)
        if r:
            return {**r, "method": "json"}
    except (json.JSONDecodeError, ValueError):
        pass
    i, j = body.find("{"), body.rfind("}")
    if 0 <= i < j:
        try:
            r = _from_obj(json.loads(body[i:j + 1]), allowed_ids)
            if r:
                return {**r, "method": "json_span"}
        except (json.JSONDecodeError, ValueError):
            pass
    m = _ANSWER_KEY.search(body)
    if m:
        c = _CONF_KEY.search(body)
        conf, rescaled = _confidence(c.group(1), bool(c.group(2))) if c else (None, False)
        return {**empty, "answer": m.group(1).upper(), "confidence": conf,
                "confidence_rescaled": rescaled, "method": "regex_key"}
    m = _LONE.match(body)
    if m:
        return {**empty, "answer": m.group(1).upper(), "method": "regex_lone"}
    return empty
