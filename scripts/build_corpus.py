"""Build the RAG corpus data/guidelines.jsonl from MedRAG Textbooks (D22) and check it for leakage.

Usage:  .venv/bin/python scripts/build_corpus.py

Source: huggingface.co/datasets/MedRAG/textbooks at a pinned revision: the 18 MedQA reference
textbooks, pre-chunked by MedRAG (<= 1000 characters per snippet). The dataset card states no
licence and the books are copyrighted, so the raw files (data/raw/) and the built corpus
(data/guidelines.jsonl) are git-ignored; only this script, the revision and the SHA-256 hashes
(data/corpus_metadata.json) are committed. Research use only.

Each output row: {id, text, source}  (id = MedRAG snippet id, text = snippet content,
source = textbook name). Rows are written in file order, then snippet order, so the file and its
hash are deterministic.

Leakage check: every word 13-gram of every dev/test question stem (all datasets in data/) is
looked up in the corpus. A question counts as "leaked" if any of its 13-grams occurs verbatim in
some snippet. 13-grams follow the GPT-3 / Brown et al. contamination convention. This is reported,
nothing is removed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO, REV = "MedRAG/textbooks", "9c72838920a1323ffa867467d3f7aa7b36b0f994"
RAW = ROOT / "data" / "raw" / "medrag_textbooks"
OUT = ROOT / "data" / "guidelines.jsonl"
META = ROOT / "data" / "corpus_metadata.json"
QUESTION_FILES = ["medqa_test", "medqa_dev", "medmcqa_test_en", "medmcqa_dev_en",
                  "medmcqa_test_hi2en", "medmcqa_dev_hi2en"]
N = 13


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def ngrams(ws: list[str]) -> set[tuple[str, ...]]:
    return {tuple(ws[i:i + N]) for i in range(len(ws) - N + 1)}


def main() -> int:
    from dotenv import load_dotenv
    from huggingface_hub import snapshot_download

    load_dotenv(ROOT / ".env", override=False)
    path = Path(snapshot_download(REPO, repo_type="dataset", revision=REV, allow_patterns=["chunk/*.jsonl"],
                                  local_dir=RAW, token=os.getenv("HF_TOKEN")))
    files = sorted((path / "chunk").glob("*.jsonl"))
    assert len(files) == 18, f"expected 18 textbook files, got {len(files)}"

    # n-grams of every dev/test question stem -> question ids
    gram_to_q: dict[tuple[str, ...], set[str]] = {}
    q_count = {}
    for name in QUESTION_FILES:
        rows = [json.loads(x) for x in (ROOT / "data" / f"{name}.jsonl").read_text().splitlines() if x.strip()]
        q_count[name] = len(rows)
        for r in rows:
            for g in ngrams(words(r["question"])):
                gram_to_q.setdefault(g, set()).add(r["question_id"])

    leaked: dict[str, list[str]] = {}
    per_book, ids, n_rows, n_empty = {}, set(), 0, 0
    with OUT.open("w") as out:
        for fp in files:
            book = fp.stem
            per_book[book] = {"snippets": 0, "raw_sha256": sha256(fp)}
            for line in fp.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                text = (r.get("content") or "").strip()
                if not text:
                    n_empty += 1
                    continue
                assert r["id"] not in ids, f"duplicate id {r['id']}"
                ids.add(r["id"])
                out.write(json.dumps({"id": r["id"], "text": text, "source": r.get("title") or book},
                                     ensure_ascii=False) + "\n")
                per_book[book]["snippets"] += 1
                n_rows += 1
                for g in ngrams(words(text)) & gram_to_q.keys():
                    for qid in gram_to_q[g]:
                        leaked.setdefault(qid, []).append(r["id"])

    by_set = {}
    for name in QUESTION_FILES:
        qids = [json.loads(x)["question_id"] for x in (ROOT / "data" / f"{name}.jsonl").read_text().splitlines()
                if x.strip()]
        hit = sorted(q for q in qids if q in leaked)
        by_set[name] = {"questions": len(qids), "leaked": len(hit),
                        "leaked_ids": {q: sorted(set(leaked[q]))[:5] for q in hit}}
    meta = {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": {"repo": REPO, "revision": REV, "licence": "none stated on the dataset card; "
                       "copyrighted textbooks; research use only; not redistributed (git-ignored)"},
            "output": {"file": OUT.name, "rows": n_rows, "empty_skipped": n_empty, "sha256": sha256(OUT)},
            "books": per_book,
            "leakage_check": {"method": f"verbatim word {N}-gram of the question stem in any snippet",
                              "by_dataset": by_set},
            "builder_sha256": sha256(Path(__file__))}
    META.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"rows": n_rows, "sha256": meta["output"]["sha256"],
                      "leaked": {k: f"{v['leaked']}/{v['questions']}" for k, v in by_set.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
