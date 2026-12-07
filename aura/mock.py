"""Offline backend: deterministic fake replies, no network, no cost.

The reply for a prompt depends only on (model, prompt). Scenario markers in the question text
let tests force behaviour: [EMPTY], [LENGTH], [MESSY], [LONE], [GARBAGE], [R429x2], [R500x1],
[AUTH401], [LOWCONF], [SPLIT] (the three agents pick different letters).
"""
from __future__ import annotations

import hashlib
import json
import re


class MockHTTPError(Exception):
    def __init__(self, status_code: int):
        super().__init__(f"mock HTTP {status_code}")
        self.status_code = status_code


class MockBackend:
    def __init__(self):
        self.failures: dict[str, int] = {}
        self.requests = 0

    def request(self, spec, prompt: str) -> dict:
        self.requests += 1
        m = re.search(r"\[R(429|500)x(\d)\]", prompt)
        if m:
            k = (spec.key, prompt)
            done = self.failures.get(k, 0)
            if done < int(m.group(2)):
                self.failures[k] = done + 1
                raise MockHTTPError(int(m.group(1)))
        if "[AUTH401]" in prompt:
            raise MockHTTPError(401)
        h = int(hashlib.sha256(f"{spec.key}|{prompt}".encode()).hexdigest(), 16)
        gold = re.search(r"\[GOLD=([ABCD])\]", prompt)
        letters = "ABCD"
        catfish = "Catfish" in prompt
        if "[SPLIT]" in prompt and not catfish:
            ans = {"sarvam30": "A", "krutrim": "B", "sarvam105": "C"}[spec.key]
        elif gold and (catfish or h % 10 < 6):
            ans = gold.group(1)
        else:
            ans = letters[h % 4]
        conf = 0.55 if "[LOWCONF]" in prompt and spec.key == "sarvam30" else round(0.6 + (h % 40) / 100, 2)
        body = json.dumps({"answer": ans, "confidence": conf, "explanation": "mock rationale", "evidence_ids": []})
        finish = "stop"
        if "[EMPTY]" in prompt and spec.key == "sarvam30":
            body = ""
        elif "[LENGTH]" in prompt and spec.key == "sarvam30":
            body, finish = "", "length"
        elif "[MESSY]" in prompt:
            body = f"Sure! Here is my answer:\n```json\n{body}\n```\nHope this helps."
        elif "[LONE]" in prompt:
            body = f"({ans})"
        elif "[GARBAGE]" in prompt and spec.key == "krutrim":
            body = "I cannot determine this."
        p = len(prompt) // 4
        return {"content": body, "finish_reason": finish, "prompt_tokens": p,
                "completion_tokens": 60 + h % 200, "reasoning_tokens": h % 150,
                "total_tokens": p + 60 + h % 200, "returned_model": f"mock-{spec.model_id}"}
