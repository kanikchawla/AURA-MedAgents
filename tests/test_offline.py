"""Offline tests (no network, no cost).  Run:  .venv/bin/python -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aura.clients import BudgetExceeded, Caller, FatalAPIError, ModelSpec  # noqa: E402
from aura.mock import MockBackend  # noqa: E402
from aura.parse import parse_reply  # noqa: E402
from aura.pipeline import BM25, ROLE_A, ROLE_B, Pipeline  # noqa: E402
from aura.report import summarize  # noqa: E402

SPECS = {k: ModelSpec(k, f"{k}-mock", "mock://local", "NONE") for k in ("s105low", "sarvam105", "s105conv")}
PRICES = {k: {"input": 1.0, "output": 1.0} for k in SPECS}


def q(marker: str = "", gold: str = "B", qid: str = "t1") -> dict:
    return {"question_id": qid, "question": f"Which drug? {marker} [GOLD={gold}]",
            "options": {"A": "a", "B": "b", "C": "c", "D": "d"}, "answer_idx": gold}


class ParseTests(unittest.TestCase):
    def test_strict(self):
        r = parse_reply('{"answer": "C", "confidence": 0.7, "explanation": "x", "evidence_ids": ["g1", "zz"]}', {"g1"})
        self.assertEqual((r["answer"], r["confidence"], r["method"], r["evidence_ids"]), ("C", 0.7, "json", ["g1"]))

    def test_fenced_and_wrapped(self):
        r = parse_reply('Here you go:\n```json\n{"answer": "b", "confidence": 0.9, "explanation": "y"}\n```\nThanks')
        self.assertEqual((r["answer"], r["method"]), ("B", "json_span"))

    def test_answer_variants(self):
        self.assertEqual(parse_reply('{"answer": "Option D) foo", "confidence": 0.5}')["answer"], "D")
        self.assertEqual(parse_reply('{"answer": "(A)", "confidence": 0.5}')["answer"], "A")
        self.assertIsNone(parse_reply('{"answer": "Aspirin", "confidence": 0.5}')["answer"])

    def test_percent_confidence(self):
        r = parse_reply('{"answer": "A", "confidence": 85, "explanation": "z"}')
        self.assertEqual((r["confidence"], r["confidence_rescaled"]), (0.85, True))
        self.assertIsNone(parse_reply('{"answer": "A", "confidence": 850}')["confidence"])

    def test_regex_fallbacks(self):
        r = parse_reply('answer: "D", confidence: 0.4 (truncated json')
        self.assertEqual((r["answer"], r["confidence"], r["method"]), ("D", 0.4, "regex_key"))
        self.assertEqual(parse_reply("The answer is B because ...")["method"], "regex_key")
        self.assertEqual(parse_reply(" (C). ")["method"], "regex_lone")
        self.assertEqual(parse_reply("A 45-year-old man has C and D")["method"], "unparsed")
        self.assertEqual(parse_reply("")["method"], "unparsed")
        self.assertEqual(parse_reply(None)["method"], "unparsed")


class CallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sleeps = []

    def tearDown(self):
        self.tmp.cleanup()

    def caller(self, cap=1e9, prices=PRICES):
        return Caller(MockBackend(), self.root, prices, SPECS, max_spend_rs=cap, sleep=self.sleeps.append)

    def test_retry_429_then_success(self):
        rec, hit = self.caller().call("s105low", "x [R429x2]")
        self.assertTrue(rec["ok"])
        self.assertEqual((rec["attempts"], rec["retry_statuses"], len(self.sleeps)), (3, [429, 429], 2))
        self.assertTrue(self.sleeps[1] > self.sleeps[0] * 0.9)

    def test_retry_5xx(self):
        rec, _ = self.caller().call("s105conv", "x [R500x1]")
        self.assertEqual((rec["ok"], rec["attempts"]), (True, 2))

    def test_401_is_fatal_and_not_retried(self):
        c = self.caller()
        with self.assertRaises(FatalAPIError):
            c.call("s105low", "x [AUTH401]")
        self.assertEqual((c.backend.requests, self.sleeps), (1, []))

    def test_cache_and_ledger(self):
        c = self.caller()
        r1, h1 = c.call("sarvam105", "same prompt")
        r2, h2 = c.call("sarvam105", "same prompt")
        self.assertEqual((h1, h2, c.backend.requests), (False, True, 1))
        c2 = self.caller()  # new process: cache and spend are reloaded from calls.jsonl
        _, h3 = c2.call("sarvam105", "same prompt")
        self.assertTrue(h3)
        self.assertAlmostEqual(c2.spent_before, r1["cost_rs"])
        self.assertEqual(len((self.root / "calls.jsonl").read_text().splitlines()), 1)

    def test_empty_and_length_logged(self):
        c = self.caller()
        r, _ = c.call("s105low", "x [EMPTY]")
        self.assertTrue(r["empty"])
        r, _ = c.call("s105low", "x [LENGTH]")
        self.assertTrue(r["length_cutoff"] and r["empty"])

    def test_budget_guards(self):
        with self.assertRaises(BudgetExceeded):
            self.caller(cap=0.001).call("s105low", "x")
        nul = {k: {"input": None, "output": None} for k in SPECS}
        with self.assertRaises(BudgetExceeded):
            self.caller(prices=nul).call("s105low", "x")

    def test_no_secret_in_ledger(self):
        os.environ["SARVAM_API_KEY"] = "sk_test_SECRET_123456"
        try:
            class Leaky(MockBackend):
                def request(self, spec, prompt):
                    raise ValueError("bad request with key sk_test_SECRET_123456")
            c = Caller(Leaky(), self.root, PRICES, SPECS, max_spend_rs=1e9, sleep=self.sleeps.append)
            rec, _ = c.call("s105low", "x")
            self.assertFalse(rec["ok"])
            self.assertNotIn("SECRET", (self.root / "calls.jsonl").read_text())
        finally:
            del os.environ["SARVAM_API_KEY"]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caller = Caller(MockBackend(), Path(self.tmp.name), PRICES, SPECS, max_spend_rs=1e9, sleep=lambda s: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_baseline(self):
        r = Pipeline(self.caller, None).run(q(), "sarvam105")
        self.assertEqual((len(r["calls"]), r["escalated"], r["catfish"]), (1, False, False))

    def test_high_confidence_no_escalation(self):
        r = Pipeline(self.caller, 0.0).run(q(), "full_norag")
        self.assertEqual((len(r["calls"]), r["escalated"]), (1, False))

    def test_low_confidence_escalates_and_reuses_baseline_calls(self):
        p = Pipeline(self.caller, 0.8)
        for m in ("s105low", "sarvam105", "s105conv"):
            p.run(q("[LOWCONF]"), m)
        r = p.run(q("[LOWCONF]"), "adaptive")
        self.assertEqual((r["escalated"], r["escalation_reason"], len(r["calls"])), (True, "low_confidence", 3))
        # D19: stage 1 reuses its baseline call; Agent A/B use role prompts, so they are new calls
        self.assertEqual([c["cache_hit"] for c in r["calls"]], [True, False, False])
        self.assertEqual([c["role"] for c in r["calls"]][1:], [ROLE_A, ROLE_B])
        self.assertFalse(r["catfish"])

    def test_split_triggers_catfish(self):
        r = Pipeline(self.caller, 1.01).run(q("[SPLIT]", gold="D"), "full_norag")
        self.assertEqual((r["agreement"], r["catfish"], r["catfish_valid"]), ("disagree", True, True))
        self.assertEqual(r["vote_answer"], "C")  # 3-way tie -> sarvam105 priority
        self.assertEqual((r["prediction"], r["final"]["source"]), ("D", "sarvam105_catfish"))
        s = summarize("full_norag", [r])
        self.assertEqual((s["catfish_helped"], s["catfish_hurt"]), (1, 0))

    def test_initial_invalid_escalates_and_failed_agent_triggers_catfish(self):
        r = Pipeline(self.caller, 0.5).run(q("[EMPTY][GARBAGE]"), "full_norag")
        self.assertEqual(r["escalation_reason"], "initial_invalid")
        self.assertEqual((r["agreement"], r["catfish"]), ("agent_failed", True))

    def test_messy_and_lone(self):
        r = Pipeline(self.caller, None).run(q("[MESSY]"), "s105low")
        self.assertEqual(r["calls"][0]["parse_method"], "json_span")
        r = Pipeline(self.caller, 0.5).run(q("[LONE]"), "adaptive")
        self.assertEqual((r["calls"][0]["parse_method"], r["escalation_reason"]), ("regex_lone", "confidence_missing"))

    def test_rag(self):
        docs = [{"id": "g1", "text": "rifampicin induces P-glycoprotein", "source": "test"},
                {"id": "g2", "text": "unrelated text about bones", "source": "test"}]
        bm = BM25(docs)
        self.assertEqual([d["id"] for d in bm.top("Which drug induces P-glycoprotein?")][:1], ["g1"])
        r = Pipeline(self.caller, 1.01, bm).run(q("rifampicin"), "full")
        self.assertIn("g1", r["retrieved_ids"])
        self.assertEqual([c["model"] for c in r["calls"]][:3], ["s105low", "sarvam105", "s105conv"])


class EndToEndMock(unittest.TestCase):
    """Runs scripts/run.py --mock on the real dev set, then resume and sweep."""

    def test_cli(self):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        py = sys.executable
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r = subprocess.run([py, "scripts/run.py", "--mock", "--dataset", "medqa_dev", "--modes", "all_norag",
                            "--threshold", "1.01", "--limit", "8", "--runs-root", tmp.name],
                           cwd=ROOT, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        summaries = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
        self.assertEqual([s["mode"] for s in summaries], ["s105low", "sarvam105", "s105conv", "adaptive", "full_norag"])
        full = summaries[-1]
        self.assertEqual((full["questions"], full["escalations"]), (8, 8))
        self.assertEqual(summaries[3]["real_calls_this_run"], 2 * 8)  # only Agent A + B calls are new (D19)
        self.assertEqual(full["real_calls_this_run"], full["catfish_runs"])  # full_norag adds only Catfish
        folder = Path(full["run_folder"])
        r = subprocess.run([py, "scripts/sweep_threshold.py", str(folder)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((folder / "threshold_sweep.json").exists())
        r = subprocess.run([py, "scripts/run.py", "--resume", str(folder)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # Must be refused whether or not the code is frozen (unfrozen: hash check; frozen: a
        # --threshold override is refused), so this test can never start a real, paid run.
        r = subprocess.run([py, "scripts/run.py", "--dataset", "medqa_test", "--modes", "adaptive",
                            "--threshold", "0.123", "--max-spend-rs", "0.01"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("REFUSED", r.stdout)


if __name__ == "__main__":
    unittest.main()
