# AURA-MedAgents: honest summary of results

All numbers come from `results/evaluation.json` and `results/results_table.md`, which
`scripts/evaluate.py` generates from the run logs in `runs/`. Every test run used the frozen code
(SHA-256 `c5b25da4…`, threshold 0.92 chosen on dev). Figures are in `results/figures/`.

## What was tested

- **System (Sarvam-only, D19):**
  1. Sarvam-105B at low reasoning effort answers first.
  2. If its confidence is below 0.92, or its reply is invalid, two more agents answer. Agent A is
     Sarvam-105B at medium effort with a differential-diagnosis role. Agent B is
     `sarvam-105b-conversations` with a guideline-review role.
  3. A majority vote decides the answer (`adaptive`).
  4. `full_norag` adds Selective Catfish: if the three disagree or one fails, Sarvam-105B critiques
     their answers and picks the final one.
  5. `rag` / `full` also give Agent B (and Catfish) the top 3 BM25 passages from 18 medical
     textbooks (MedRAG Textbooks, D22).
- **Data:**
  - 150 MedQA-USMLE test questions (English).
  - 150 MedMCQA test questions translated English → Hindi → English with IndicTrans2. Round-trip
    chrF++ is 68.65.
  - The same 150 MedMCQA questions in the original English, as a control.

## Main results (accuracy, 95% Wilson interval)

| | MedQA English | MedMCQA Hindi→English | MedMCQA direct Hindi |
|---|---|---|---|
| Sarvam-105B low (stage 1 alone) | 89.3 [83.4, 93.3] | 70.7 [62.9, 77.4] * | 76.0 [68.6, 82.1] * |
| Sarvam-105B medium | 89.3 [83.4, 93.3] | 70.0 [62.2, 76.8] | 70.7 [62.9, 77.4] |
| Sarvam-105B-conversations | 72.0 [64.3, 78.6] | not run | not run |
| adaptive | 90.0 [84.2, 93.8] | 71.3 [63.6, 78.0] | **76.7** [69.3, 82.7] |
| full_norag (+ Catfish) | 90.0 [84.2, 93.8] | **73.3** [65.7, 79.8] | **76.7** [69.3, 82.7] |
| rag | 90.0 [84.2, 93.8] | 71.3 [63.6, 78.0] | not run |
| full (+ Catfish + RAG) | 90.0 [84.2, 93.8] | 72.7 [65.0, 79.2] | not run |

\* Taken from the stage-1 calls of the `adaptive` run (same model, prompt and settings as the
single-model baseline).

MedMCQA in the original English with Sarvam-105B medium scored 75.3 [67.9, 81.5].

## What improved

- **The multi-agent modes never did worse than a single model on English.** On MedQA, every
  multi-agent mode scored 135/150 against 134/150 for the best single model. Escalation fixed 1
  stage-1 error and broke none.
- **The gain on Hindi is larger, but not statistically significant.** `full_norag` beat
  Sarvam-105B medium on 10 questions and lost on 5. The exact McNemar p-value is 0.30.
- **Catfish helped only on Hindi.** On Hindi it ran on 26% of questions, fixed 4 answers and broke 1.
  On English it ran on 9.3%, fixed none and broke none.
- **Escalation adapts to difficulty.** It triggered on 20.7% of English questions and on 46.0% of
  Hindi questions, so extra cost goes where the model is less sure.
- **Agreement made the multi-agent system reliable.** Every multi-agent run had a valid final answer
  for all 150 questions (100%). On English, Sarvam-105B low left 2 questions without a usable answer and Sarvam-105B medium
  left 3.
- **The ensemble clearly beats the non-reasoning model.** Every multi-agent mode beat
  Sarvam-105B-conversations on English by 27 questions to 0 (p < 0.0001).

## What did not improve

- **No multi-agent mode significantly beat Sarvam-105B (low or medium) alone.** Every McNemar
  p-value against those two baselines is at least 0.29. With 150 questions per dataset, a gap of
  a few questions cannot be distinguished from chance.
- **RAG gave no gain.**
  - It produced exactly the same answers as the no-RAG modes on English (0 wins, 0 losses).
  - On Hindi it was even or slightly worse: `rag` 1 win / 1 loss, `full` 2 wins / 3 losses.
  - Agent B never cited a retrieved passage.
  - On Hindi, Agent B was worse with passages (25/69 correct on escalated questions) than
    without (30/69).
  - Likely causes: retrieval searches on the whole question, BM25 matches keywords only, and noisy
    back-translated questions bring up off-topic passages.
- **Medium reasoning effort was no better than low effort, and worse on direct Hindi.** Medium vs
  low: 134 vs 134 on English, 105 vs 106 on Hindi→English, 106 vs 114 on direct Hindi. Medium also
  costs slightly more.

## Direct Hindi (model reads the Hindi question)

- **The multi-agent system did best here: 115/150 (76.7%) for `adaptive` and `full_norag`.**
  - Against Sarvam-105B medium it won 17 questions and lost 8 (p = 0.11), the largest gain in the
    project, though still not significant.
  - Against stage 1 alone (Sarvam-105B low, 114/150) it won 3–4 and lost 2–3, so nearly all of
    the gain over medium effort comes from stage 1 itself.
- **Escalation** triggered on 43 questions (28.7%). The agents disagreed on 26 of them.
- **Catfish** ran 26 times, fixing 1 answer and breaking 1, so it added nothing on direct Hindi.
- **Parsing:** every multi-agent answer was valid. Sarvam kept the JSON keys and letters in
  English and wrote only the explanation in Hindi. Sarvam-105B medium left 1 reply unparsed.
- **Direct Hindi was as good as or better than translating back to English.**
  - `full_norag`: 115 direct vs 110 back-translated (14 / 9 questions, p = 0.40).
  - Stage 1: 114 vs 106 (16 / 8, p = 0.15).
  - Medium: 106 vs 105 (14 / 13, p = 1.0).
- **Dental:** `full_norag` on direct Hindi scored 19/33 on dental questions, the best of any run,
  and 96/117 on the others.

## Hindi and translation

- **The round trip through Hindi cost about 5 points.** On the same questions Sarvam-105B medium
  scored 113/150 in the original English and 105/150 after Hindi → English. 15 questions were
  right only in English and 7 only after translation (McNemar p = 0.13, not significant with 150
  questions).
- **Translation errors seen:** changed medical terms, e.g. "manual removal of placenta" became
  "removing the tube by hand", and "batwing sign" became "batting sign".
- **Dental questions are the weak point in both languages.** They make up 33 of the 150 MedMCQA
  test questions:

  | Subjects | English original | Hindi→English | `full_norag`, Hindi→English |
  |---|---|---|---|
  | Dental | 15/33 | 14/33 | 15/33 |
  | Non-dental | 98/117 | 91/117 | 95/117 |

## Cost

Costs are standalone, per 150 questions:

| Mode | MedQA English | MedMCQA Hindi→English | MedMCQA direct Hindi |
|---|---|---|---|
| Sarvam-105B medium | Rs 13.81 | Rs 12.89 | Rs 15.89 |
| adaptive | Rs 20.19 | Rs 23.51 | Rs 21.92 |
| full_norag | Rs 22.84 | Rs 28.23 | Rs 26.18 |
| full | Rs 23.03 | Rs 29.38 | not run |

The multi-agent system costs about 1.5× (English) to 2.2× (Hindi) a single 105B call.
Total project spend across all 1,933 real API calls (pings, dev and test) is **Rs 157.20**, within
the Rs 1,000 cap. These rupee amounts use provisional prices (Rs 15 per million input tokens and
Rs 60 per million output tokens) that have not been checked against the Sarvam dashboard.

## Limitations

- **Sarvam only.** Sarvam-30B was deprecated (HTTP 400) and Krutrim was unavailable, so all agents
  are versions of Sarvam-105B. This limits how different the agents' views can be (D18, D19).
- **Small test sets.** 150 questions per dataset give confidence intervals of about ±5–7 points.
  Detecting gaps of 2–3 points would need about 500–1,000 questions.
- **The Hindi is machine-translated.** It is IndicTrans2 output, not Hindi written by clinicians.
  In the Hindi→English runs the model saw the Hindi translated back into English; in the
  direct-Hindi runs it read the Hindi itself.
- **A few questions may refer to images.** About 4 MedQA test questions and 1 MedMCQA dev question
  appear to refer to images that are not included. They were kept unchanged.
- **One untranslated option.** One back-translated option stayed in Hindi ("भाषा").
- **The RAG corpus is copyrighted.** The textbooks are copyrighted and have no stated licence, so
  the corpus is not redistributed. The leakage check only covers questions of 13 or more words
  (all MedQA questions, but only 52 of 150 MedMCQA questions); no leakage was found.
- **RAG was added after the main freeze.** It was evaluated as a separate experiment, with no code
  change (D22).
- **Rupee costs are provisional** (see Cost).

## Earlier architecture's Hindi test set (D26)

The new system was also run on the earlier project's 150 Hindi MedMCQA questions, exactly as the
earlier system saw them, so old and new can be compared question by question. The numbers come
from `results/old_vs_new.json` (`hindi_same_questions`).

| | Hindi→English | Direct Hindi |
|---|---|---|
| New: Sarvam-105B low (stage 1 alone)* | 110/150 (73.3%) | 116/150 (77.3%) |
| New: `adaptive` | 109/150 (72.7%) | 110/150 (73.3%) |
| New: `full_norag` | 110/150 (73.3%) | 116/150 (77.3%) |
| Old: Sarvam-105B zero-shot | 99/150 (66.0%) | 89/150 (59.3%) |
| Old: Sarvam-105B MDAgents + Catfish | 19/40 (47.5%) | not run |
| Old: Claude Haiku 5.5 zero-shot | 112/150 (74.7%) | 119/150 (79.3%) |
| Old: Claude Haiku 5.5 MDAgents + Catfish | 107/150 (71.3%) | not run |

\* From the stage-1 calls of the `adaptive` run.

Paired comparisons of `full_norag` with earlier runs on the same questions (wins = only the new
system right; losses = only the earlier run right):

| Earlier run | Questions | Wins / losses | p |
|---|---|---|---|
| Sarvam MDAgents + Catfish, Hindi→English | 40 | 7 / 1 | 0.070 |
| Sarvam zero-shot, Hindi→English | 150 | 19 / 8 | 0.052 |
| Haiku MDAgents + Catfish, Hindi→English | 150 | 16 / 13 | 0.71 |
| Haiku zero-shot, Hindi→English | 150 | 12 / 14 | 0.85 |
| Sarvam zero-shot, direct Hindi | 150 | 32 / 5 | < 0.0001 |
| Haiku zero-shot, direct Hindi | 150 | 12 / 15 | 0.70 |

- **Against the earlier multi-agent systems** the new one is ahead but not significantly: 25 vs 19
  of 40 against Sarvam MDAgents + Catfish, and 110 vs 107 against Haiku MDAgents + Catfish. It uses
  3,823 tokens per question against 36,784 (Sarvam) and 25,659 (Haiku).
- **Against earlier Sarvam alone on direct Hindi** it wins clearly (116 vs 89). Part of that gap is
  the earlier free-text parser: 22 earlier answers were unparsed, and read post hoc the earlier
  score would be 68.0%.
- **Earlier Claude Haiku 5.5 alone is still level or slightly ahead** on this set (119 direct, 112
  Hindi→English).
- **Escalation without Catfish hurt on direct Hindi here.** Voting fixed 5 stage-1 answers and broke
  11 (`adaptive` 110 vs stage 1 116). Catfish ran on 35 questions, fixed 6 and broke none, which
  brought `full_norag` back to 116. On Hindi→English, voting fixed 4 and broke 5, and Catfish fixed
  3 and broke 2.
- **Results on this set agree with the new set:** `full_norag` scored 116 vs 115 on direct Hindi and
  110 vs 110 on Hindi→English.
