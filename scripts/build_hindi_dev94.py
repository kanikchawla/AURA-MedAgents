"""Build data/medmcqa_dev94_hi.jsonl from the earlier project's unused 100-question Hindi dev split (no API calls).

Drops every question that is also in a test set, matched by id or by normalised Hindi or English text.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "btp_experiments" / "btp_code" / "data"


def read(p):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def norm(s):
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


src = OLD / "medmcqa_bdev_hi_native" / "test.jsonl"
hi, en = read(src), read(OLD / "medmcqa_bdev_en" / "test.jsonl")
assert [r["id"] for r in hi] == [r["id"] for r in en]
assert [r["answer_idx"] for r in hi] == [r["answer_idx"] for r in en]
ids, texts = set(), set()
for p in sorted((ROOT / "data").glob("medmcqa_*test_*.jsonl")):
    for q in read(p):
        ids.add(q.get("source_question_id") or q["question_id"])
        ids.add(q["question_id"])
        texts.add(norm(q["question"]))
for q in read(OLD / "medmcqa_en" / "test.jsonl"):  # English originals of the earlier test set
    texts.add(norm(q["question"]))
clash = {r["id"] for r in hi if r["id"] in ids} | {r["id"] for r in hi + en if norm(r["question"]) in texts}
print("questions", len(hi), "dropped because they are in a test set", len(clash), sorted(clash))
hi = [r for r in hi if r["id"] not in clash]
rows = [{"question_id": f"{r['id']}-hi", "question": r["question"], "options": r["options"],
         "answer_idx": r["answer_idx"], "source": "earlier project data/medmcqa_bdev_hi_native",
         "split": "validation", "subject_name": r.get("subject"), "language": "hi",
         "source_question_id": r["id"]} for r in hi]
dst = ROOT / "data" / "medmcqa_dev94_hi.jsonl"
dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
(ROOT / "data" / "dev94_metadata.json").write_text(json.dumps(
    {"rows": len(rows), "from": "btp_experiments/btp_code/data/medmcqa_bdev_hi_native/test.jsonl",
     "from_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
     "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(), "dropped_in_test": sorted(clash)}, indent=2) + "\n")
