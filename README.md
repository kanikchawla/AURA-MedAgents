# AURA-MedAgents

Multi-agent clinical decision-making with Indian LLMs (B.Tech final-year project).

Sarvam-only (D19). Sarvam-105B at low reasoning effort answers first. When its confidence is
low, two more agents answer independently: Agent A (Sarvam-105B, medium effort, differential
diagnosis role) and Agent B (`sarvam-105b-conversations`, a non-reasoning variant, guideline
reviewer role, with BM25 passages in RAG mode). If the three disagree, Sarvam-105B runs a
Selective Catfish step: it critiques the alternatives and picks the final answer. Every design
decision is logged in [DEVIATIONS.md](DEVIATIONS.md).

> Status: data, pipeline and mock tests done; dev pilot part 1 run (2 baselines). Translation
> (IndicTrans2), the rest of the dev pilot, test runs and evaluation are still to come.

## Setup

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in your keys; .env is git-ignored and never printed
```

Keys are read only from environment variables (`SARVAM_API_KEY`, and `HF_TOKEN` for
IndicTrans2). A pre-commit hook (`scripts/check_secrets.py`) blocks commits that contain
`.env` or a key.

## Layout

| Path | What |
|---|---|
| `aura/parse.py` | Reply parser: strict JSON, then a `{...}` span, then regex fallbacks |
| `aura/clients.py` | Environment-only keys, retry with backoff, call cache, spend ledger, budget guard |
| `aura/pipeline.py` | Prompts, BM25, modes `s105low sarvam105 s105conv adaptive full_norag rag full` |
| `aura/report.py` | Per-run summary computed from `results.jsonl` |
| `aura/mock.py` | Offline fake backend for tests |
| `config/prices.json` | Rs per 1M tokens (must be filled before any paid run) |
| `config/run_settings.json` | Dev-chosen threshold, used by test runs |
| `scripts/build_data.py` | Builds the fixed-seed datasets and `data/metadata.json` |
| `scripts/run.py` | Runs modes; each invocation writes new `runs/<UTC>_<dataset>_<mode>/` folders |
| `scripts/sweep_threshold.py` | Exact threshold sweep from an always-escalate dev run |
| `scripts/freeze.py` | Records the code SHA-256 before test runs |
| `scripts/ping.py` | One tiny call per model to check availability (well under Rs 1) |

## Reproduce

```bash
.venv/bin/python scripts/build_data.py                       # data/*.jsonl + metadata.json (free)
.venv/bin/python -m unittest discover -s tests -v            # offline tests (free)
.venv/bin/python scripts/run.py --mock --dataset medqa_dev --modes all_norag --threshold 1.01
```

Paid steps run only after approval and in this order: `ping.py`, then the dev pilot
(`run.py --dataset medqa_dev ... --max-spend-rs N`), `sweep_threshold.py`, `freeze.py`, and
finally the test runs. Each run folder holds `config.json` (data and code hashes, models, prices,
threshold), `results.jsonl` (one row per question, with every call's tokens, Rs, latency and
`finish_reason`) and `summary.json`. `runs/calls.jsonl` is the append-only record of every real
API call and of total spend. Interrupted runs continue with `--resume <folder>`.

## Data

`data/metadata.json` records the sources (pinned revisions), seed, filters, pool sizes and the
SHA-256 of every file.

- **MedQA-USMLE 4-option** (CC-BY-4.0): 150 test questions from the test split and 30 dev
  questions from the train split, with no overlap.
- **MedMCQA** validation split (Apache-2.0): 150 test + 30 dev questions, single-answer only.
  Hindi versions are added in the translation phase.
