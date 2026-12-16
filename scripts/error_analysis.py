"""Error analysis of the original MedQA test run of full_norag (no API calls; D29).

The counts are computed from the logs. TYPE is a manual reading of each question and answer, drafted with AI
assistance and NOT checked by a clinician. Writes results/error_analysis.json and results/error_analysis.md.
"""
import ast
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ["20261207T214327Z", "20261214T172744Z", "20261214T182401Z"]
IMG, DX, MG, FACT = ("needs an image the model never sees", "confused similar conditions",
                     "wrong next step (management or ethics)", "wrong medical fact or association")
TYPE = {
    "00340": (IMG, "CT scan not available as text; stage 1 and Agent A gave no valid answer"),
    "00587": (IMG, "ultrasound not available; chose the classic diabetic anomaly, key is ventricular septal defect"),
    "00284": (IMG, "cardiac curve not available; chose preload reduction, key describes digoxin"),
    "00822": (DX, "chose carotenemia and dismissed the raised direct bilirubin as a data error"),
    "00265": (DX, "chose a pleural tumour over lung cancer after asbestos and smoking"),
    "00228": (DX, "chose dengue over chikungunya"),
    "00044": (DX, "chose fibroids over adenomyosis"),
    "00106": (MG, "chose repeat CT for a growing nodule, key is PET"),
    "00307": (MG, "chose the court, key is another family member"),
    "00285": (MG, "chose to confirm adrenal insufficiency first, key is to treat"),
    "00564": (MG, "chose adding bupropion, key is lowering the citalopram dose"),
    "00579": (FACT, "right disease, wrong description of the bone lesion"),
    "01184": (FACT, "wrong artery for the posterior septum"),
    "00993": (FACT, "wrong most concerning complication after thrombolysis"),
    "00909": (FACT, "chose tetralogy of Fallot for Down syndrome, key is omphalocele"),
}
# Questions that refer to a picture or graph that is not in the text (keyword search, then read by hand).
IMAGE_QUESTIONS = ["00475", "01079", "00340", "00587", "00727", "00116", "00685", "01248", "00284"]


def load(stamp):
    path = ROOT / "runs" / f"{stamp}_medqa_test_full_norag_t0.92" / "results.jsonl"
    return {r["id"]: r for r in map(json.loads, filter(str.strip, path.read_text().splitlines()))}


runs = [load(s) for s in RUNS]
wrong = {i: r for i, r in runs[0].items() if not r["correct"]}
assert {i.rsplit("-", 1)[1] for i in wrong} == set(TYPE)
items = []
for i, r in wrong.items():
    agents = r["agents"] if isinstance(r["agents"], list) else ast.literal_eval(r["agents"])
    votes = [a["answer"] for a in agents[:3] if a.get("valid") in (True, "True")]
    kind, note = TYPE[i.rsplit("-", 1)[1]]
    items.append({"id": i, "type": kind, "note": note, "gold": r["gold"], "predicted": r["prediction"],
                  "escalated": r["escalated"], "valid_votes": votes,
                  "three_agents_same_wrong_answer": len(votes) == 3 and len(set(votes)) == 1,
                  "some_agent_right": r["gold"] in votes, "runs_wrong": sum(not x[i]["correct"] for x in runs)})
img = [runs[0][f"medqa-test-{q}"]["correct"] for q in IMAGE_QUESTIONS]
rep = {"errors": len(items), "by_type": dict(Counter(x["type"] for x in items)),
       "escalated": sum(x["escalated"] for x in items),
       "three_agents_same_wrong_answer": sum(x["three_agents_same_wrong_answer"] for x in items),
       "some_agent_right": sum(x["some_agent_right"] for x in items),
       "wrong_in_all_3_runs": sum(x["runs_wrong"] == 3 for x in items),
       "image_questions": len(img), "image_questions_wrong": img.count(False), "items": items}
(ROOT / "results" / "error_analysis.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n")
md = ["# The 15 MedQA errors of full_norag (original run)", "",
      "Types are a manual reading drafted with AI assistance; a clinician has not checked them.", "",
      "| Question | Type | What went wrong | Key | Ours | Sent to team | Wrong in N of 3 runs |", "|---|---|---|---|---|---|---|"]
md += [f"| {x['id']} | {x['type']} | {x['note']} | {x['gold']} | {x['predicted']} | {'yes' if x['escalated'] else 'no'} | {x['runs_wrong']} |"
       for x in sorted(items, key=lambda x: x["type"])]
(ROOT / "results" / "error_analysis.md").write_text("\n".join(md) + "\n")
print(json.dumps({k: v for k, v in rep.items() if k != "items"}, indent=1))
