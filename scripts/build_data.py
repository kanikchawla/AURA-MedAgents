"""Build the fixed-seed English datasets (no API cost).

Usage:  .venv/bin/python scripts/build_data.py [--out data]

Downloads (once, into data/raw/) the pinned revisions of
  - GBaker/MedQA-USMLE-4-options  (phrases_no_exclude_{test,train}.jsonl)
  - openlifescienceai/medmcqa     (data/validation-00000-of-00001.parquet)
and writes
  medqa_test.jsonl (150, test split)   medqa_dev.jsonl (30, train split)
  medmcqa_test_en.jsonl (150)          medmcqa_dev_en.jsonl (30)   (validation split)
plus metadata.json with seed, pool sizes, filters and a SHA-256 fingerprint of every file.

Sampling: each subset k shuffles its whole pool with random.Random(SEED + k) and walks the
shuffled list, skipping any question whose normalised text was already seen (duplicates and
dev/test overlap). k = 0 MedQA test, 1 MedQA dev, 2 MedMCQA test, 3 MedMCQA dev.
MedQA dev additionally excludes any train question whose normalised text appears anywhere in
the MedQA test split. MedMCQA dev excludes every MedMCQA test question.
The MedMCQA `exp` (answer explanation) field is dropped: it is never shown to any model.
Output rows: question_id, question, options {A..D}, answer_idx, source, split, + metadata.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 2026
SOURCES = {
    "medqa_test": ("GBaker/MedQA-USMLE-4-options", "0fb93dd23a7339b6dcd27e241cb9b5eca62d4d18",
                   "phrases_no_exclude_test.jsonl", "medqa_test.jsonl"),
    "medqa_train": ("GBaker/MedQA-USMLE-4-options", "0fb93dd23a7339b6dcd27e241cb9b5eca62d4d18",
                    "phrases_no_exclude_train.jsonl", "medqa_train.jsonl"),
    "medmcqa_validation": ("openlifescienceai/medmcqa", "91c6572c454088bf71b679ad90aa8dffcd0d5868",
                           "data/validation-00000-of-00001.parquet", "medmcqa_validation.parquet"),
}
LICENCES = {"GBaker/MedQA-USMLE-4-options": "cc-by-4.0", "openlifescienceai/medmcqa": "apache-2.0"}
SIZES = {"medqa_test": 150, "medqa_dev": 30, "medmcqa_test_en": 150, "medmcqa_dev_en": 30}
LETTERS = "ABCD"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def fetch(raw: Path) -> dict:
    raw.mkdir(parents=True, exist_ok=True)
    info = {}
    for key, (repo, rev, remote, local) in SOURCES.items():
        path = raw / local
        if not path.exists():
            url = f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{remote}"
            print("Downloading", url, flush=True)
            tmp = path.with_suffix(path.suffix + ".part")
            urllib.request.urlretrieve(url, tmp)
            tmp.rename(path)
        info[key] = {"repo": repo, "revision": rev, "file": remote, "sha256": sha256(path)}
    return info


def load_medqa(path: Path, split: str) -> list[dict]:
    rows = []
    for i, line in enumerate(path.read_text().splitlines()):
        if not line.strip():
            continue
        r = json.loads(line)
        assert set(r["options"]) == set(LETTERS) and r["answer_idx"] in LETTERS
        assert r["options"][r["answer_idx"]] == r["answer"]
        rows.append({"question_id": f"medqa-{split}-{i:05d}", "question": r["question"],
                     "options": {k: r["options"][k] for k in LETTERS}, "answer_idx": r["answer_idx"],
                     "source": SOURCES["medqa_test"][0], "split": split, "meta_info": r.get("meta_info")})
    return rows


def load_medmcqa(path: Path) -> tuple[list[dict], int]:
    import pyarrow.parquet as pq

    table = pq.read_table(path).to_pylist()
    rows = []
    for r in table:
        if r["choice_type"] != "single":
            continue
        opts = [r["opa"], r["opb"], r["opc"], r["opd"]]
        if any(o is None or not o.strip() for o in opts) or len({norm(o) for o in opts}) < 4:
            continue
        if r["cop"] not in (0, 1, 2, 3) or not (r["question"] or "").strip():
            continue
        rows.append({"question_id": f"medmcqa-{r['id']}", "question": r["question"].strip(),
                     "options": {LETTERS[i]: opts[i].strip() for i in range(4)},
                     "answer_idx": LETTERS[r["cop"]], "source": SOURCES["medmcqa_validation"][0],
                     "split": "validation", "subject_name": r["subject_name"],
                     "topic_name": r["topic_name"]})
    return rows, len(table)


def sample(pool: list[dict], n: int, k: int, exclude: set[str]) -> list[dict]:
    order = list(pool)
    random.Random(SEED + k).shuffle(order)
    out, seen = [], set(exclude)
    for r in order:
        t = norm(r["question"])
        if t in seen:
            continue
        seen.add(t)
        out.append(r)
        if len(out) == n:
            return out
    raise RuntimeError(f"pool too small for subset k={k}")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "data")
    p.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    args = p.parse_args()

    sources = fetch(args.raw)
    medqa_test = load_medqa(args.raw / "medqa_test.jsonl", "test")
    medqa_train = load_medqa(args.raw / "medqa_train.jsonl", "train")
    medmcqa, medmcqa_total = load_medmcqa(args.raw / "medmcqa_validation.parquet")

    subsets = {}
    subsets["medqa_test"] = sample(medqa_test, SIZES["medqa_test"], 0, set())
    subsets["medqa_dev"] = sample(medqa_train, SIZES["medqa_dev"], 1, {norm(r["question"]) for r in medqa_test})
    subsets["medmcqa_test_en"] = sample(medmcqa, SIZES["medmcqa_test_en"], 2, set())
    subsets["medmcqa_dev_en"] = sample(medmcqa, SIZES["medmcqa_dev_en"], 3,
                                       {norm(r["question"]) for r in subsets["medmcqa_test_en"]})

    ids = [r["question_id"] for rows in subsets.values() for r in rows]
    assert len(ids) == len(set(ids)), "question_id collision"
    for a, b in (("medqa_test", "medqa_dev"), ("medmcqa_test_en", "medmcqa_dev_en")):
        assert not {norm(r["question"]) for r in subsets[a]} & {norm(r["question"]) for r in subsets[b]}

    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, rows in subsets.items():
        path = args.out / f"{name}.jsonl"
        write_jsonl(path, rows)
        outputs[path.name] = {"rows": len(rows), "sha256": sha256(path),
                              "answer_counts": dict(sorted(Counter(r["answer_idx"] for r in rows).items()))}

    meta = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": SEED,
        "sampling": "random.Random(SEED + k).shuffle(pool), take first n with unseen normalised "
                    "question text; k=0 MedQA test, 1 MedQA dev, 2 MedMCQA test, 3 MedMCQA dev; "
                    "MedQA dev excludes all MedQA test-split texts; MedMCQA dev excludes MedMCQA test",
        "sources": sources,
        "licences": LICENCES,
        "filters": {"medmcqa": "choice_type == 'single'; non-empty, pairwise-distinct options; "
                               "`exp` field dropped"},
        "pool_sizes": {"medqa_test": len(medqa_test), "medqa_train": len(medqa_train),
                       "medmcqa_validation_total": medmcqa_total,
                       "medmcqa_validation_single_valid": len(medmcqa)},
        "outputs": outputs,
        "builder_sha256": sha256(Path(__file__)),
    }
    (args.out / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(outputs, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
