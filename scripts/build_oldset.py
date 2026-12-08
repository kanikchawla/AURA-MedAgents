"""Copy the earlier project's Hindi MedMCQA test set into this project's data format (no API calls).

Usage:  .venv/bin/python scripts/build_oldset.py [--old ../btp_experiments/btp_code]

Reads the earlier set read-only, in both forms the earlier runs used:
  data/medmcqa_hi_tt/test.jsonl      Hindi translated back to English ("translate-test")
  data/medmcqa_hi_native/test.jsonl  Hindi
and writes data/medmcqa_oldset_test_hi2en.jsonl, data/medmcqa_oldset_test_hi.jsonl and
data/oldset_metadata.json (SHA-256 of every input and output). Question text, options and gold
answers are copied unchanged, so the new system sees exactly what the earlier system saw (D26).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORMS = {"hi2en": ("medmcqa_hi_tt", "hi2en"), "hi": ("medmcqa_hi_native", "hi")}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", type=Path, default=ROOT.parent / "btp_experiments" / "btp_code")
    args = ap.parse_args()
    meta = {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": "earlier BTP project (MDAgents + Catfish), Hindi MedMCQA test set", "files": {}}
    ids = None
    for suffix, (folder, lang) in FORMS.items():
        src = args.old / "data" / folder / "test.jsonl"
        rows = [json.loads(x) for x in src.read_text().splitlines() if x.strip()]
        out_rows = []
        for r in rows:
            assert set(r["options"]) == {"A", "B", "C", "D"} and r["answer_idx"] in r["options"], r["id"]
            out_rows.append({"question_id": f"{r['id']}-{suffix}", "question": r["question"],
                             "options": r["options"], "answer_idx": r["answer_idx"],
                             "source": "earlier project data/" + folder, "split": "validation",
                             "subject_name": r.get("subject"), "language": lang,
                             "source_question_id": r["id"]})
        order = [r["id"] for r in rows]
        assert ids is None or order == ids, "the two forms must list the same questions in the same order"
        ids = order
        dst = ROOT / "data" / f"medmcqa_oldset_test_{suffix}.jsonl"
        dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out_rows))
        meta["files"][dst.name] = {"from": f"{folder}/test.jsonl", "from_sha256": sha256(src),
                                   "rows": len(out_rows), "sha256": sha256(dst)}
        print(dst.name, len(out_rows))
    (ROOT / "data" / "oldset_metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
