# AURA-MedAgents paper: review and improvements (2026-12-14)

## Done in this revision (no cost)

| # | Change | Where |
|---|---|---|
| 1 | Prof. M.P.S. Bhatia added back as fourth author (mpsbhatia@nsut.ac.in, from his NSUT profile; please confirm) | author block |
| 2 | Abstract: fixed a broken sentence ("discuss a case report gains" → "discuss a case have reported gains") | abstract |
| 3 | **New result: the gate works.** Accepted stage-1 answers 87.9–98.3% correct vs 44.2–56.9% for escalated ones; confidence AUROC 0.77–0.93 | new Table "Gate analysis", abstract, contributions |
| 4 | **New result: oracle headroom.** On the Hindi sets, 7–13 escalated questions had a right answer from some agent but the final answer was wrong; on MedQA, 12 of 31 escalated questions had no right agent | same table, Discussion |
| 5 | Latency reported: 6.0 s per question (MedQA) and 14.3–14.9 s (Hindi) for `full_norag` | Cost |
| 6 | Limitation added: confidences are coarse (0.95 alone is 35–55% of them) | Limitations |

The numbers come from `scripts/gate_analysis.py` → `results/gate_analysis.json` (logged as D27 in DEVIATIONS.md).

## What reviewers are most likely to criticise, and how to fix it

Ordered by how much each would raise the chance of acceptance.

| Priority | Weakness | Fix | Cost |
|---|---|---|---|
| **High** | Test sets of 150: no gain over the best single model is significant | Re-run `s105low`, `sarvam105` and `full_norag` on 500 MedQA + 500 MedMCQA Hindi questions | about Rs 350 at Rs 0.09–0.19 per question per mode (needs your OK; cap Rs 1,000, Rs 288.42 spent) |
| **High** | Missing standard baselines: self-consistency (5 samples, majority vote) and always-escalate (team on every question) | Two extra modes on the 3 test sets | self-consistency about Rs 200 (5 calls per question), always-escalate about Rs 50–70 (needs your OK) |
| ~~Medium~~ **Done (D28)** | One run per mode; no variance | Repeated `full_norag` (gives `s105low` and `adaptive` too) 2 more times on MedQA; added to the paper | Rs 47.17 spent |
| Medium | All agents are Sarvam; no second Indian model family | Add a non-Sarvam agent as Agent B (design change: needs your decision) | depends on the model |
| Medium | Machine-translated Hindi only | Have 50 questions checked or written by a Hindi-speaking clinician or medical student | time, no money |
| Low | Threshold chosen for cost, not accuracy | Report a test-set threshold sweep clearly marked as post hoc (no new calls) | free |
| ~~Low~~ **Done (D29)** | No error analysis by question type | In the paper; per-question table in `results/error_analysis.md`. Ask a clinician to confirm the types | free |
| ~~Medium~~ **Done (D30)** | Majority vote misses right answers on Hindi | Five rules compared on 94 Hindi dev questions; none beat the current system, so nothing changed. In the paper | Rs 26.64 spent |

## Before submission

1. Pick the venue; use its template and page limit. For double-blind review set `\blindtrue` in `main.tex`.
2. Confirm all four email addresses (Kanik's and Vaibhav's may need `.ug23`).
3. Check every reference against the original paper (volume, pages, year).
4. Adjust the AI-assistance statement to the venue's policy.
5. Compile on Overleaf and check that the tables fit the column (Table "Gate analysis" is the widest).
6. Get Prof. Bhatia's approval of the final text before submitting.
