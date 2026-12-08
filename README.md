# AURA-MedAgents

Multi-agent clinical decision-making with Indian LLMs (B.Tech final-year project).

This design uses Sarvam models only (DEVIATIONS D19).

1. Sarvam-105B at low reasoning effort answers first.
2. When its confidence is below 0.92, or its reply is invalid, two more agents answer
   independently:
   - Agent A: Sarvam-105B at medium effort, with a differential-diagnosis role.
   - Agent B: `sarvam-105b-conversations`, a variant that does no step-by-step reasoning, with a
     guideline-reviewer role. In RAG mode it also gets BM25 passages from 18 medical textbooks.
3. A majority vote over the three answers decides.
4. If the three disagree, Sarvam-105B runs a Selective Catfish step: it critiques the
   alternatives and picks the final answer.

Every design decision is logged in [DEVIATIONS.md](DEVIATIONS.md).

**Results:** [results/SUMMARY.md](results/SUMMARY.md) is the honest summary.
[results/results_table.md](results/results_table.md) has the full tables, confidence intervals and
McNemar tests, and `results/figures/` has the figures.

The headline numbers:
- **English MedQA:** 135/150 (90.0%) for every multi-agent mode, against 134/150 for Sarvam-105B
  alone (not significant).
- **Hindi MedMCQA:** 110/150 (73.3%) for `full_norag`, against 105/150 for Sarvam-105B medium
  (p = 0.30).
- **Direct Hindi MedMCQA:** 115/150 (76.7%) for `adaptive` and `full_norag`, against 106/150
  for Sarvam-105B medium (p = 0.11) and 114/150 for stage 1 alone.
- **RAG:** no gain.
- **Spend:** Rs 157.20 in total.

## Setup

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in your keys; .env is git-ignored and never printed
```

Keys are read only from environment variables: `SARVAM_API_KEY`, plus `HF_TOKEN` for the
IndicTrans2 and corpus downloads. A pre-commit hook (`scripts/check_secrets.py`) blocks any commit
that contains `.env` or a key.

## Layout

| Path | What |
|---|---|
| `aura/parse.py` | Reply parser: strict JSON, then a `{...}` span, then regex fallbacks |
| `aura/clients.py` | Environment-only keys, retry with backoff, call cache, spend ledger, budget guard |
| `aura/pipeline.py` | Prompts, BM25, modes `s105low sarvam105 s105conv adaptive full_norag rag full` |
| `aura/report.py` | Per-run summary computed from `results.jsonl` |
| `aura/freeze.py` | Code hash used to freeze the code before test runs |
| `aura/mock.py` | Offline fake backend for tests |
| `config/prices.json` | Rs per 1M tokens (provisional) |
| `config/run_settings.json` | Dev-chosen threshold (0.92), used by test runs |
| `config/code_freeze.json` | Frozen code SHA-256 |
| `scripts/build_data.py` | Builds the fixed-seed datasets and `data/metadata.json` |
| `scripts/translate.py` | MedMCQA EN -> HI -> EN with IndicTrans2 (local), round-trip chrF++ |
| `scripts/build_corpus.py` | RAG corpus from MedRAG Textbooks plus a 13-gram leakage check |
| `scripts/run.py` | Runs modes; each invocation writes new `runs/<UTC>_<dataset>_<mode>/` folders |
| `scripts/sweep_threshold.py` | Exact threshold sweep from an always-escalate dev run |
| `scripts/freeze.py` | Records the code SHA-256 before test runs |
| `scripts/evaluate.py` | Tables, Wilson CIs, exact McNemar and figures, generated from `runs/` |
| `scripts/ping.py` | One tiny call per model to check availability |

## Reproduce

Free steps (no API cost):

```bash
.venv/bin/python scripts/build_data.py
```

```bash
.venv/bin/python scripts/translate.py
```

```bash
.venv/bin/python scripts/build_corpus.py
```

```bash
.venv/bin/python -m unittest discover -s tests -v
```

```bash
.venv/bin/python scripts/evaluate.py
```

`build_data.py` writes `data/*.jsonl` and `metadata.json`. `translate.py` needs about 2 GB in
`hf_cache/` and about 45 min on CPU. `build_corpus.py` writes `data/guidelines.jsonl`, which is
git-ignored. `evaluate.py` re-creates `results/` from the committed `runs/`.

The paid steps, in the order they were run:

```bash
.venv/bin/python scripts/run.py --dataset medqa_dev --modes all_norag --threshold 1.01 --max-spend-rs 20
```

```bash
.venv/bin/python scripts/sweep_threshold.py runs/<..._medqa_dev_full_norag_t1.01>
```

```bash
.venv/bin/python scripts/freeze.py
```

```bash
.venv/bin/python scripts/run.py --dataset medqa_test --modes all_norag --max-spend-rs 60
```

```bash
.venv/bin/python scripts/run.py --dataset medmcqa_test_hi2en --modes sarvam105,adaptive,full_norag --max-spend-rs 52
```

```bash
.venv/bin/python scripts/run.py --dataset medmcqa_test_en --modes sarvam105 --max-spend-rs 18
```

```bash
.venv/bin/python scripts/run.py --dataset medqa_test --modes rag,full --max-spend-rs 4
```

```bash
.venv/bin/python scripts/run.py --dataset medmcqa_test_hi2en --modes rag,full --max-spend-rs 6
```

The last of those runs (Hindi `full`) stopped at its Rs 6 cap and was finished with
`run.py --resume <folder> --max-spend-rs 2`.

Test runs refuse to start unless the code hash matches `config/code_freeze.json`. Each run folder
holds:
- `config.json`: data, code and corpus hashes, models, prices and threshold.
- `results.jsonl`: one row per question, with every call's tokens, Rs, latency and
  `finish_reason`.
- `summary.json`: the per-run summary.

`runs/calls.jsonl` is the append-only record of every real API call. It also serves as the cache,
so re-running reuses earlier replies and costs nothing. Interrupted runs continue with
`--resume <folder>`.

## Data

`data/metadata.json`, `data/translation_metadata.json` and `data/corpus_metadata.json` record the
sources (at pinned revisions), seeds, filters and the SHA-256 of every file.

- **MedQA-USMLE 4-option** (CC-BY-4.0): 150 test questions from the test split and 30 dev
  questions from the train split, with no overlap.
- **MedMCQA validation split** (Apache-2.0): 150 test + 30 dev questions, single-answer only. Each
  set exists in the original English, in Hindi, and translated back to English.
- **MedRAG Textbooks**, for RAG: 125,847 snippets from 18 textbooks. No licence is stated and the
  books are copyrighted, so the corpus is not committed. It is for research use only.
