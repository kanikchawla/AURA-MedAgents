# DEVIATIONS.md: design decisions and deviations

Every design decision, every deviation from the original architecture or the draft
`aura_simplified.py`, and every decision you made is logged here, newest last. Each entry has a
date, what changed, why, and who decided it.

## Frozen code hash
- Frozen 2026-12-07T21:43:17Z (2026-12-08 03:13 IST): code SHA-256
  `c5b25da428b86e444ff73897587d994d39e43f7f964c961b44e46a4fdbe5dd9e` at commit `b88b089db972`,
  threshold 0.92. Covers `aura/*.py`, `scripts/run.py`, `config/prices.json`,
  `config/run_settings.json` (record: `config/code_freeze.json`). Prices are the provisional
  Rs 15 / 60 per 1M tokens (D18); confirmed prices would change only the Rs figures, which can be
  recomputed from logged tokens without re-running.

## Decisions

### D1 (2026-12-07): Fresh project, no reuse of earlier work
New folder `AURA-MedAgents/`. The only input is the draft `aura_simplified.py` pasted by the user.
No code, results or architecture are taken from other folders. *Decided by: user.*

### D2 (2026-12-07): Catfish trigger = disagreement OR a failed agent
After escalation, Catfish runs when the agents' answers differ, or when an agent returned no
valid answer (agreement cannot be established). It does NOT run when all agents agree but
confidence is low. This differs from the draft, which also triggered Catfish when the final
confidence was below the threshold. *Decided by: user (2026-12-07).*

### D3 (2026-12-07): Call reuse across modes
Independent assessments (single-model baselines and escalation agents) use one shared prompt
and fixed sampling parameters. Calls are cached by (model, prompt, parameters) and reused across
modes, so `adaptive` / `full_norag` reuse the baseline runs' calls. Only Catfish calls (and the
Sarvam-30B initial call when it is not yet cached) cost extra. The draft used different role text
for the baseline ("Independent clinical assessment") and escalation ("Independent differential
diagnosis") prompts. Consequence: within one dataset the multi-agent modes and the baselines are
not independent samples. That is intended: McNemar comparisons are paired on the same agent
outputs. *Decided by: user (2026-12-07).*

### D4 (2026-12-07): RAG deferred
`rag` and `full` modes are built but not run. Whether to build a licensed, leakage-checked corpus
is decided after the dev pilot. `full_norag` (escalation + Catfish, no retrieval) is the main
multi-agent mode. *Decided by: user (2026-12-07).*

### D5 (2026-12-07): Extras approved
(a) One tiny ping call per provider in Phase 0. (b) An extra `sarvam105` test run on the
original English text of the 150 MedMCQA test questions, to separate translation loss from
dataset difficulty (can still be dropped at the cost review). (c) Keep only MedMCQA questions
with `choice_type == "single"`, provided the dataset card confirms what the field means.
*Decided by: user (2026-12-07).*

### D6 (2026-12-07): Single token budget of 8192
The draft retried a failed call with a larger budget (2048 then 8192; 8192 then 16384 for
Sarvam-105B). Following the spec, each call makes one attempt with `max_tokens=8192`, and Sarvam
calls send `reasoning_effort="low"`. Length cut-offs and empty replies are logged, not retried
with a bigger budget. *Decided by: spec.*

### D7 (2026-12-07): Keys read from environment, with optional git-ignored `.env`
Keys are read from the environment variables `SARVAM_API_KEY`, `KRUTRIM_API_KEY`,
`KRUTRIM_BASE_URL` and `KRUTRIM_MODEL_ID`. For convenience, a git-ignored `.env` file is loaded
into the environment at start-up (python-dotenv). Keys are never printed, logged or committed. A
local pre-commit hook blocks commits that contain `.env` or any current key value. The draft's
hard-coded key variables are removed. *Decided by: spec; `.env` loader is an implementation detail.*

### D8 (2026-12-08): Datasets built by `scripts/build_data.py`; earlier unscripted copy superseded
Data files from an earlier, discarded turn existed in `data/` without the script that made them,
so they could not be reproduced. `scripts/build_data.py` now downloads pinned HF revisions into
`data/raw/` (SHA-256 checked, same raw hashes as before) and samples with seed 2026:
`random.Random(2026 + k).shuffle(pool)`, then takes the first n questions with unseen normalised
text (k = 0 MedQA test, 1 MedQA dev, 2 MedMCQA test, 3 MedMCQA dev). MedQA dev excludes every
text in the MedQA test split; MedMCQA dev excludes MedMCQA test. MedMCQA keeps `choice_type ==
"single"` with four non-empty distinct options (2,795 of 4,183) and drops `exp`. Two builds gave
identical hashes. The old copy was moved (not deleted) to
`data/superseded_unscripted_build_20261207/` (git-ignored); it was never used in any run.
*Decided by: Claude, within the approved plan (Phase 1).*

### D9 (2026-12-08): Parser
Order: strict JSON, then first-`{`-to-last-`}`, then a regex for `answer: X` / `answer is X`,
then a reply that is only a lone letter (`B`, `(B)`, `B.`). Free text that merely contains
letters is NOT guessed (counted as unparsed). Answers like `Option D) ...` or `(A)` are accepted.
A confidence in (1, 100] or with `%` is read as a percentage and flagged `confidence_rescaled`.
The method used is logged on every call; summaries report the unparsed count.
*Decided by: spec + Claude; may be tuned on dev only.*

### D10 (2026-12-08): Escalation triggers
Escalate when Sarvam-30B's confidence < threshold (as drafted), when its reply is unusable (as
drafted), and also when it gives an answer but no readable confidence (new; logged as
`confidence_missing`). `adaptive` = escalation + majority vote, no Catfish (as drafted); ties
resolved by fixed priority sarvam105 > sarvam30 > krutrim (as drafted). The Catfish prompt lists
prior agents with their model names (as drafted). Temperature 0.1 (as drafted).
*Decided by: draft; `confidence_missing` by Claude.*

### D11 (2026-12-08): Retries
Up to 6 attempts on 429, 5xx, connection errors and timeouts: wait 2 s x 2^attempt (cap 60 s,
+-25 % jitter), or the server's `Retry-After` when given. 401/403/404 stop the run immediately and
are never retried. Other 4xx (e.g. 400) are logged as failed calls, not retried.
*Decided by: spec + Claude for the constants.*

### D12 (2026-12-08): Call cache, spend ledger and budget guards
Every real API call is appended once to `runs/calls.jsonl` (append-only, committed with the runs as
evidence; it holds no keys). It is the D3 cache (successful replies, including empty/length-cut ones, are reused;
transport failures are not cached and are retried on resume) and the spend ledger. Cost in Rs is
computed from logged tokens x `config/prices.json`. Paid runs refuse to start while a needed price
is null, need `--max-spend-rs` for the invocation, and refuse any call whose worst-case cost
(8,192 output tokens) could push total all-time spend over Rs 1,000. Summaries report
`cost_rs_new_this_run` (money actually spent) and `cost_rs_standalone` (what the mode costs on its
own, counting reused calls). *Decided by: Claude, within the approved plan.*

### D13 (2026-12-08): Early-failure guard replaces the draft's "stop pilot on first failure"
A run stops (exit 2, resumable) if a model's first 5 fresh replies are all unusable, so a wrong
setting cannot burn money across 150 questions. Single failures are logged and reported instead.
*Decided by: Claude.*

### D14 (2026-12-08): Threshold tuning procedure (dev only)
Run `full_norag` on dev with `--threshold 1.01` (every question escalates). Because escalation
calls do not depend on the threshold, `scripts/sweep_threshold.py` computes accuracy, escalation
and Catfish rates for every threshold exactly, with no extra calls, and prints Sarvam-30B's
confidence histogram. The chosen value goes into `config/run_settings.json` before freezing.
**The rule for picking the threshold still needs the user's decision.**
*Decided by: Claude (procedure); choice rule pending.*

### D15 (2026-12-08): Freeze enforcement
`scripts/freeze.py` hashes the pipeline files, prices and run settings (`aura/freeze.py`
`FROZEN_FILES`), requires them committed and the threshold set, and writes
`config/code_freeze.json`. `scripts/run.py` refuses `*_test` datasets unless the current hash
equals the frozen one, and takes the threshold only from `config/run_settings.json`.
*Decided by: spec (rule 4).*

### D16 (2026-12-08): No extra dependencies for tests and BM25
Tests use the standard-library `unittest` (not pytest) and BM25 is a small built-in Okapi
implementation (k1 = 1.5, b = 0.75) instead of `rank-bm25`, so nothing new was installed.
RAG code is tested on a toy corpus only; no corpus exists (D4). *Decided by: Claude.*

### D17 (2026-12-08): Architecture confirmed as implemented
The user confirmed the pipeline in `aura/pipeline.py` as is, before any paid run:
(1) after escalation Sarvam-30B's answer counts as one of three votes, and "all agree" means all
three; (2) Catfish runs on disagreement or a failed agent (D2); (3) a missing confidence
escalates (D10); (4) the Catfish prompt shows model names, as in the draft; (5) the threshold is
chosen on dev only by the D14 sweep, with the choice rule still to be decided (O6); (6) Krutrim-2-12B
is required for `krutrim`, `adaptive` and `full_norag`; if it is unavailable, stop and ask.
*Decided by: user (2026-12-08).*

### D18 (2026-12-08): Sarvam-30B replaced by Sarvam-105B at low reasoning effort (option 1)
`sarvam-30b` is deprecated on the API (O1). The user chose option 1: the first answerer is
Sarvam-105B with `reasoning_effort=low` (mode/key `s105low`), and the escalation agent, the
`sarvam105` baseline and the Catfish adjudicator use Sarvam-105B with `reasoning_effort=medium`.
Medium rather than high was chosen by Claude because the default effort already produced empty,
length-cut replies at 4,096 tokens in the user's Colab; this can be revisited on dev.
Consequence: the "cheap first" stage saves reasoning tokens, not model size, and the first stage and
the escalation agent are the same underlying model (less heterogeneity than the original design).
Prices in `config/prices.json` are set to the highest published 105B rate (Rs 15 / 60 per 1M
tokens), not yet confirmed on the user's dashboard; Rs can be recomputed from logged tokens.
*Decided by: user (option 1, 2026-12-08); effort level and provisional prices by Claude.*

### D19 (2026-12-08): Sarvam-only architecture (Krutrim dropped)
The user has access to Sarvam only, so Krutrim-2-12B is dropped and the user approved this
architecture (2026-12-08):
- **Stage 1** `s105low`: Sarvam-105B, `reasoning_effort=low`, neutral role ("Independent clinical
  assessment"), the same prompt as its baseline, so the baseline call is reused.
- **Agent A** `sarvam105`: Sarvam-105B, `reasoning_effort=medium`, role "differential-diagnosis
  specialist". No retrieved passages.
- **Agent B** `s105conv`: `sarvam-105b-conversations`, role "evidence and guideline reviewer";
  receives the BM25 passages in `rag`/`full`. A ping (`runs/ping_20261207T203517Z/`) showed it is a
  non-reasoning variant: 0 reasoning tokens, 15 completion tokens, 0.19 s, valid JSON.
- **Vote** over the 3 valid agents; a tie goes to sarvam105 > s105low > s105conv.
- **Catfish**: Sarvam-105B, effort medium; each prior assessment now carries its model AND role.
- **Baselines**: `s105low`, `sarvam105`, `s105conv`, all with the neutral role and no evidence.
Consequences:
(a) Agent A/B use role prompts, so escalation calls are new calls and do not reuse the baselines
(D3 now applies only to stage 1 and to calls shared between `adaptive` and `full_norag`);
(b) the agents differ by reasoning effort, variant (reasoning vs non-reasoning), role and
evidence, not by vendor. The report must state this as a limitation: "heterogeneous roles and
variants within one Indian LLM family";
(c) D17 points 1, 4 and 6 are superseded: the three voters are s105low, Agent A and Agent B; the
Catfish prompt shows model and role; Krutrim is no longer required;
(d) `s105conv` price assumed equal to Sarvam-105B (Rs 15 / 60 per 1M tokens) until confirmed.
Also added: `scripts/run.py --runs-root` (mock runs only), so the end-to-end test uses a clean
temporary cache; `scripts/ping.py <model ...>` to check named models.
*Decided by: user (architecture, 2026-12-08); role wording and tie order by Claude, may be tuned on dev only.*

### D20 (2026-12-08): Confidence threshold 0.92 (chosen on dev)
Rule: escalate when stage-1 confidence < 0.92. Evidence (dev only,
`runs/20261207T203828Z_medqa_dev_full_norag_t1.01/threshold_sweep.json`): dev accuracy was 26/30
for `adaptive` and `full_norag` at every threshold, so the choice was made on cost and design
intent. At 0.92, 5/30 dev questions (16.7%) escalate, including 3 of the 4 questions stage 1 got
wrong; confidence is concentrated (20/30 at exactly 0.95), but lower values were more common
among wrong answers (3/4 wrong at <= 0.90 vs 2/26 correct). Escalation did not fix any dev error:
the errors were shared by all agents. Stored in `config/run_settings.json`; test runs read it from
there and the code will be frozen before any test run. *Decided by: user (2026-12-08).*

### D21 (2026-12-08): Hindi data built with IndicTrans2 dist-200M (local)
`scripts/translate.py` translated the 150 test + 30 dev MedMCQA questions (question and all four
options) EN -> HI with `ai4bharat/indictrans2-en-indic-dist-200M` (rev 2cfd0a20) and HI -> EN with
`ai4bharat/indictrans2-indic-en-dist-200M` (rev d66a2122), on CPU, beam 5, no sampling. The
system's Hindi input is the HI -> EN text (`data/medmcqa_<split>_hi2en.jsonl`); the Hindi text is
kept in `data/medmcqa_<split>_hi.jsonl`. Round-trip chrF++ (sacrebleu, word_order=2, corpus level,
round-trip English vs original English): **test 68.65** (questions
68.49, options 68.66); **dev
64.67** (questions 68.45, options
61.13). Hashes and settings: `data/translation_metadata.json`.
Notes: 1B models did not fit on the free disk (O3), so the distilled 200M models were used;
`transformers` is pinned to 4.57.6 because IndicTransToolkit 1.1.1 and the model code break on 5.x;
generation uses `use_cache=False` because the pinned model code cannot use the newer KV-cache
objects (same outputs, slower). Data checks: 0 empty Hindi segments; 11 test Hindi segments have no
Devanagari, all purely numeric options (e.g. "7.2gm", "100%"); 1 back-translated option stayed in
Hindi ("भाषा", "language"), left unedited; no question ended with duplicate options.
Observed translation noise includes drug names (e.g. Cefaclor -> "Sefeclore").
*Decided by: user (install approved 2026-12-08); settings by Claude.*

### D22 (2026-12-08): RAG corpus = MedRAG Textbooks; RAG evaluated after the main freeze
D4 deferred the corpus until after the dev pilot. Claude did not bring that decision back to the
user then; the user raised it on 2026-12-08 and chose MedRAG Textbooks over Wikipedia-medical and
StatPearls (StatPearls' terms forbid redistribution). `scripts/build_corpus.py` downloads
`MedRAG/textbooks` at rev 9c728389 (18 MedQA reference textbooks, pre-chunked to <= 1000 characters
by MedRAG) and writes `data/guidelines.jsonl`: **125,847 snippets**, SHA-256
`fc1c149c847a718458485eb6cdc92ad1b273ceff67b8a305a256988fac2f9d7f` (details in
`data/corpus_metadata.json`). The dataset card states no licence and the books are copyrighted, so
the raw files and the corpus are git-ignored and only the script and hashes are committed;
research use only.
Leakage check (verbatim word 13-gram of the question stem in any snippet): **0 leaked** in every
dev and test set. Limitation: only stems with at least 13 words can be checked, i.e. all 150 MedQA
test stems but only 52/150 MedMCQA English and 53/150 hi2en test stems.
The RAG code (BM25 k1=1.5, b=0.75, top 3, query = question stem; passages go to Agent B and, in
`full`, to Catfish) was already part of the frozen code, so the code hash does not change; every
`rag`/`full` run records `docs_sha256`. Local check: index build about 5 s, about 0.2-2.6 s per
query, about 1 GB RAM. Order: dev pilot of `rag` and `full` first, test runs only after approval.
These runs are reported as a separate, post-freeze experiment.
Dev pilot (2026-12-08, threshold 1.01, `runs/20261208T050859Z_medqa_dev_{rag,full}_t1.01/`):
`rag` 26/30 and `full` 27/30, against 26/30 for their no-RAG twins (`adaptive`, `full_norag`);
paired: `rag` 0 wins / 0 losses, `full` 1 win / 0 losses. Agent B was right on 20/30 with
passages vs 21/30 without. All 30 questions retrieved 3 passages, but Agent B and Catfish cited
none of them (`evidence_ids` empty in every reply). New spend Rs 1.86.
Test runs (user-approved 2026-12-08, frozen code, threshold 0.92, corpus fc1c149c), paired against
their no-RAG twins on the same questions:
`medqa_test` `rag` 135/150 vs `adaptive` 135 (0 wins / 0 losses); `full` 135/150 vs
`full_norag` 135 (0 / 0). `medmcqa_test_hi2en` `rag` 107/150 vs 107 (1 / 1); `full` 109/150 vs
110 (2 / 3). Agent B on escalated questions: English 13/31 with passages vs 12/31 without; Hindi
25/69 vs 30/69. Agent B cited no passage in any test reply; final answers citing a passage: English
0 (`rag`) and 1 (`full`), Hindi 1 and 10, all from Catfish. The Hindi `full` run stopped at the Rs 6
cap at 127/150 and was finished with `--resume` (Rs 2 cap, user-approved) in the same folder.
RAG test spend Rs 9.95.
*Decided by: user (corpus choice, 2026-12-08); build and check by Claude.*

### D23 (2026-12-08): Test-suite bug created two duplicate test runs (no cost)
The last check in `tests/test_offline.py` expected `run.py --dataset medqa_test --modes s105low`
to be refused because the code was not frozen. After the freeze the run was allowed, so running
the offline tests twice created `runs/20261208T053343Z_medqa_test_s105low/` and
`runs/20261208T053401Z_medqa_test_s105low/`. Both were served entirely from the call cache: 0 real
API calls, Rs 0, the same 134/150 answers as the original run. They are kept as found, not
deleted. Fixes: the test now asks for a `--threshold` override, which `run.py` refuses whether or
not the code is frozen, so the suite can never start a paid run; `scripts/evaluate.py` uses the
first complete run per (dataset, mode), i.e. the original `20261207T214327Z_medqa_test_s105low`.
All evaluation numbers are unchanged (checked). `tests/` is not part of the frozen files.
*Found and fixed by Claude.*

### D24 (2026-12-08): Direct-Hindi evaluation added
The Hindi results so far used back-translated input (`medmcqa_*_hi2en`), so the model never read
Hindi. On the user's request the IndicTrans2 Hindi text (`medmcqa_*_hi`, built in D21) was run
directly, with the frozen code and threshold (no code change; the prompt instructions stay
English). Dev pilot first (`sarvam105`, 30 questions): 20/30, 30/30 replies parsed as JSON,
Rs 2.93. Test (user-approved, cap Rs 60, `runs/20261208T082920Z_medmcqa_test_hi_*`):
`sarvam105` 106/150, `adaptive` 115/150, `full_norag` 115/150; stage 1 alone (derived) 114/150;
escalation 28.7%; Catfish 26 runs, helped 1, hurt 1; new spend Rs 42.07. `scripts/evaluate.py`
now reports direct Hindi (tables, McNemar, figures) and compares the three input forms of the same
150 questions (original English, Hindi→English, direct Hindi).
*Decided by: user (2026-12-08); run by Claude.*

### D25 (2026-12-08): Comparison with the earlier architecture, and the new end-semester report
- **What:** `scripts/compare_old.py` reads the earlier project's per-question logs
  (`../btp_experiments/btp_code/results/*__s0__shard*.jsonl`, read-only, no API calls). It pairs
  them with the new MedQA runs by normalised question text and writes `results/old_vs_new.json` and
  `results/figures/old_vs_new.png`.
- **Same questions:** the earlier and new MedQA test sets are the same 150 questions. The earlier
  Sarvam MDAgents and MDAgents + Catfish runs covered only the first 40, so those two comparisons
  use 40 questions; every other earlier run, and every new run, uses all 150. Finishing the earlier
  Sarvam runs on the other 110 questions was estimated at about Rs 690 and was not done. The MedMCQA
  samples share only 5 questions, so Hindi is compared at aggregate level only.
- **Report:** `report/overleaf/` (`main.tex` + `figs/`, zipped as `report/overleaf.zip`) rewrites
  the end-semester report around the new architecture, with a short account of the earlier one and
  the comparison. Every number is copied from `results/evaluation.json` and
  `results/old_vs_new.json`; earlier-architecture numbers that have no per-question log here
  (Wilson CIs, Rs per run, Hindi runs) are taken from the earlier report. The report was not
  compiled locally because no LaTeX installation is available.
- **Who:** requested by the user; no design or code change to the frozen pipeline.

### D26 (2026-12-08): New system run on the earlier project's Hindi test set (paired old-vs-new)
- **Why:** the earlier and new Hindi MedMCQA sets share only 5 questions, so the earlier
  comparison was aggregate only. The user approved about Rs 55 to run the new system on the
  earlier set.
- **Data:** `scripts/build_oldset.py` copies the earlier set unchanged (question text, options and
  gold answers) from `../btp_experiments/btp_code/data/medmcqa_hi_tt` and `medmcqa_hi_native` into
  `data/medmcqa_oldset_test_hi2en.jsonl` and `data/medmcqa_oldset_test_hi.jsonl`. The SHA-256 of
  every input and output is in `data/oldset_metadata.json`. No code change: `run.py` takes any data
  file and enforced the frozen hash and threshold 0.92.
- **Runs:** `adaptive` and `full_norag` on both forms (4 runs in `runs/20261208T115231Z_*` and
  `runs/20261208T162001Z_*`), all complete, 100% valid. They cost about Rs 57; the total project
  spend is now Rs 214.61.
- **Analysis:** `scripts/compare_old.py` (section `hindi_same_questions` of
  `results/old_vs_new.json`) pairs these runs with the earlier runs by question ID.
- **Who:** requested by the user.

### D27 (2026-12-14): Post-hoc gate analysis for the conference paper (no API calls)
- **Why:** to show whether the confidence gate escalates the right questions, for the paper.
- **What:** `scripts/gate_analysis.py` reads the existing `full_norag` and `adaptive` test runs (3 main sets and
  the 2 earlier-set runs of D26) and writes a new file, `results/gate_analysis.json`: stage-1 accuracy on accepted
  vs escalated questions, per-agent and oracle accuracy on escalated questions, and the AUROC of the stage-1
  confidence. No result file was edited, no code in `aura/` changed, nothing was spent.
- **Findings:** accepted stage-1 answers were 87.9--98.3% correct vs 44.2--56.9% on escalated ones; AUROC 0.77--0.93.
  On the Hindi sets the final answer missed 7--13 escalated questions that some agent answered correctly.
- **Who:** requested by the user (paper review).

### D28 (2026-12-14): Two fresh repeats of `full_norag` on MedQA test (Rs 47.17)
- **Why:** reviewers will ask whether one run per mode is stable (paper revision, item "repeat runs").
- **What:** `scripts/repeat_run.py` runs the frozen `scripts/run.py` with the call cache disabled (no frozen file
  changed; the code hash still matches). Two new folders: `runs/20261214T172744Z_medqa_test_full_norag_t0.92` and
  `runs/20261214T182401Z_medqa_test_full_norag_t0.92`, each with a `repeat.json` note. `scripts/repeat_analysis.py`
  writes `results/repeat_analysis.json`; `s105low` and `adaptive` are derived from each run's stage-1 and vote answers.
- **Findings (correct of 150, original + 2 repeats):** s105low 134/135/133, adaptive 135/134/135, full_norag
  135/133/136. Run-to-run spread (2--3) equals the single-model vs full-system gap, so on English they are tied.
  Escalated 31/33/31; only 18 escalated in all runs, 46 in any. Repeat 1: full_norag lost to stage 1 by 2 vs 4.
- **Cost:** Rs 22.90 + Rs 24.27 = Rs 47.17 (user approved about Rs 46). Total spend now Rs 261.78 of Rs 1,000.
- **Who:** approved by the user ("2 repeats, ~Rs 46").

### D29 (2026-12-16): Voting-rule check on dev, error analysis, tokens chart (no API calls)
- **Voting rules:** `scripts/vote_rules_dev.py` scored four rules on the MedQA dev run (30 questions, the only dev run
  with all three votes). Majority 26, sum of confidences 26, Agent A only 26, most confident agent 25; oracle 26.
  No rule can beat the majority vote there, so the design is unchanged and no rule was tried on any test set.
- **Error analysis:** `scripts/error_analysis.py` writes `results/error_analysis.json` and `.md`. Counts come from the
  logs; the error types are a manual reading drafted with AI assistance, not checked by a clinician.
- **Chart:** `scripts/plot_tokens.py`; in the paper it replaces `old_vs_new.png`, which is kept in `results/figures/`.
- **Correction:** the paper's total spend was still the pre-D28 figure; now Rs 261.78 for 2,993 calls.
- **Who:** requested by the user ("do free ones").

### D30 (2026-12-16): Choosing a voting rule on a Hindi dev set (plan written before the run)
- **Data:** `data/medmcqa_dev94_hi.jsonl`, from the earlier project's unused 100-question Hindi dev split. 6 of the 100
  were in this project's Hindi test sets and were dropped (`scripts/build_hindi_dev94.py`).
- **Run:** `full_norag` with threshold 1.01, so all three agents answer every question; frozen code unchanged. Cap Rs 30.
- **Rules, fixed in advance** in `scripts/vote_rules_hindi_dev.py`: majority, sum of confidences, most confident agent,
  Agent A first, more confident of stage 1 and Agent A. All are applied after the frozen gate (0.92).
- **Pass mark, fixed in advance:** adopt the best rule only if it gets at least 3 more of 94 right than the current
  system (majority + Selective Catfish). Only then is it applied, once, to the saved Hindi test answers.
- **Caveat:** the per-agent test totals in the D27 gate table were already known when the rules were listed.
- **Result:** no rule adopted, design unchanged, test sets not touched. Correct of 94: current 70, majority 70, sum of
  confidences 69, most confident agent 69, stage 1/A by confidence 69, Agent A first 67, oracle 76. Stage 1 alone 70.
  The gate escalated 37. Always escalating also gave 70, at 5,288.9 vs 3,807.4 tokens per question (these last two
  figures were added to the script after the choice). `results/vote_rules_hindi_dev.json`.
- **Cost:** Rs 26.64. Total spend Rs 288.42 of Rs 1,000 (3,312 calls).
- **Who:** approved by the user ("Yes, run it", about Rs 30).

## Open issues (Stop 1, 2026-12-07)

- **O1: Sarvam-30B availability.** The public Sarvam docs (checked 2026-12-07) list only
  `sarvam-105b` and `sarvam-105b-conversations` on `/v1/chat/completions`. `sarvam-30b` appears in
  no pricing table or model list. Pending a ping call with the user's key.
- **O2: Krutrim-2-12B availability.** No public Krutrim Cloud page lists Krutrim-2 as a priced API
  model or gives a model ID. Pending a ping call with the user's key/base URL.
- **O3: Local hardware (checked 2026-12-07).** Apple M1, 8 GB RAM, 7.2 GB free disk.
  - The IndicTrans2 1B models (`ai4bharat/indictrans2-en-indic-1B`, `indictrans2-indic-en-1B`)
    are 8.9 GB and 8.2 GB of repository files (about half that if only one weight format is
    downloaded). Both together do not fit on the free disk.
  - The distilled 200M models (`*-dist-200M`, 2.2 GB and 1.8 GB of repository files) would fit.
  - Running Krutrim-2-12B or Sarvam-30B locally is not feasible on this machine.
- **O4: IndicTrans2 models are gated on HuggingFace (`gated=auto`).** Downloading them needs a
  HuggingFace account, acceptance of the model terms, and an access token. The user must do that
  themselves. Licence: MIT.
- **Datasets (checked 2026-12-07 via the HF API):** `GBaker/MedQA-USMLE-4-options` is not gated,
  is about 0.02 GB and has tag `license:cc-by-4.0`. `openlifescienceai/medmcqa` is not gated, is
  about 0.09 GB and has tag `license:apache-2.0`.
- **O5 (2026-12-08): Prices unknown.** `config/prices.json` has null prices, so every paid run
  refuses to start. They must be filled from the providers' official pricing pages (URL and date
  recorded) before the dev pilot.
- **O6 (2026-12-08): Threshold choice rule** (see D14) needs the user's decision before freezing.
- **O1 update (2026-12-08): `sarvam-30b` is deprecated on the API.** Ping
  `runs/ping_20261207T194452Z/` (user's key): `models.list` returns only `sarvam-105b` and
  `sarvam-105b-conversations`; a chat call to `sarvam-30b` returned HTTP 400 "Model 'sarvam-30b'
  has been deprecated". `sarvam-105b` works with `reasoning_effort=low`, `max_tokens=8192`:
  finish_reason=stop, 64 prompt + 380 completion tokens (363 reasoning), 0.98 s. The first-stage
  model must be substituted; **waiting for the user's choice** (no design change made).
- **O2 update (2026-12-08):** Krutrim not checked: no `KRUTRIM_*` variables in `.env`.
- **O2 closed (2026-12-08):** Krutrim is not used (D19).
- **O6 closed (2026-12-08):** threshold 0.92 (D20).
