"""Translate MedMCQA EN -> HI -> EN with IndicTrans2 (local, no API cost) and report round-trip chrF++.

Usage:  .venv/bin/python scripts/translate.py [--splits test dev] [--limit N]

Needs HF_TOKEN in the environment (or the git-ignored .env) and accepted model terms for
  ai4bharat/indictrans2-en-indic-dist-200M  and  ai4bharat/indictrans2-indic-en-dist-200M.
Models are pinned to fixed revisions and cached in hf_cache/ (git-ignored); only
model.safetensors and the small tokenizer/config files are downloaded.

Writes, per split:
  data/medmcqa_<split>_hi.jsonl     Hindi question + options (the "Hindi" benchmark text)
  data/medmcqa_<split>_hi2en.jsonl  Hindi translated back to English (the system's input)
  data/translation_metadata.json    models, revisions, settings, chrF++, SHA-256 of outputs
Deterministic: CPU, beam search (num_beams=5), no sampling. use_cache=False: the pinned model code
is incompatible with the KV-cache objects of transformers 4.57 (outputs are unchanged, only slower).
chrF++ = sacrebleu CHRF(word_order=2), round-trip English vs original English, corpus level,
reported separately for questions and options (a translation-quality check only).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "en-hi": ("ai4bharat/indictrans2-en-indic-dist-200M", "2cfd0a20057756d756bf3e53528f492afc52f91a",
              "eng_Latn", "hin_Deva"),
    "hi-en": ("ai4bharat/indictrans2-indic-en-dist-200M", "d66a2122ad6d28184f3dc3797b652bd80ae3f65f",
              "hin_Deva", "eng_Latn"),
}
ALLOW = ["*.json", "*.py", "model.SRC", "model.TGT", "model.safetensors", "LICENSE"]
NUM_BEAMS, MAX_LEN, BATCH = 5, 256, 8
LETTERS = "ABCD"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Translator:
    def __init__(self, repo: str, rev: str, src: str, tgt: str, cache: Path):
        import torch
        from huggingface_hub import snapshot_download
        from IndicTransToolkit.processor import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self.torch, self.src, self.tgt = torch, src, tgt
        path = snapshot_download(repo, revision=rev, allow_patterns=ALLOW, cache_dir=cache,
                                 token=os.getenv("HF_TOKEN"))
        self.tok = AutoTokenizer.from_pretrained(path, trust_remote_code=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(path, trust_remote_code=True).eval()
        self.ip = IndicProcessor(inference=True)

    def __call__(self, texts: list[str]) -> list[str]:
        out = []
        for i in range(0, len(texts), BATCH):
            batch = self.ip.preprocess_batch(texts[i:i + BATCH], src_lang=self.src, tgt_lang=self.tgt)
            enc = self.tok(batch, truncation=True, padding="longest", return_tensors="pt",
                           return_attention_mask=True)
            with self.torch.inference_mode():
                gen = self.model.generate(**enc, use_cache=False, min_length=0, max_length=MAX_LEN,
                                          num_beams=NUM_BEAMS, num_return_sequences=1, do_sample=False)
            dec = self.tok.batch_decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            out += self.ip.postprocess_batch(dec, lang=self.tgt)
        return out


def flatten(rows: list[dict]) -> list[str]:
    return [t for r in rows for t in [r["question"]] + [r["options"][k] for k in LETTERS]]


def unflatten(rows: list[dict], texts: list[str], suffix: str) -> list[dict]:
    out, it = [], iter(texts)
    for r in rows:
        q = next(it)
        opts = {k: next(it) for k in LETTERS}
        out.append({**r, "question": q, "options": opts, "language": suffix,
                    "source_question_id": r["question_id"]})
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--splits", nargs="+", default=["test", "dev"])
    p.add_argument("--limit", type=int, help="first N questions only (smoke test; writes to scratch --out)")
    p.add_argument("--out", type=Path, default=ROOT / "data")
    args = p.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=False)
    import sacrebleu
    import torch

    torch.manual_seed(0)
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    cache = ROOT / "hf_cache"
    t0 = time.perf_counter()
    en_hi = Translator(*MODELS["en-hi"], cache)
    hi_en = Translator(*MODELS["hi-en"], cache)
    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "models": {k: {"repo": v[0], "revision": v[1], "src": v[2], "tgt": v[3]} for k, v in MODELS.items()},
            "settings": {"num_beams": NUM_BEAMS, "max_length": MAX_LEN, "batch": BATCH, "device": "cpu",
                         "do_sample": False},
            "versions": {"torch": torch.__version__, "transformers": __import__("transformers").__version__,
                         "sacrebleu": sacrebleu.__version__},
            "translator_sha256": sha256(Path(__file__)), "limit": args.limit, "splits": {}}
    chrf = sacrebleu.metrics.CHRF(word_order=2)
    for split in args.splits:
        src_path = ROOT / "data" / f"medmcqa_{split}_en.jsonl"
        rows = [json.loads(x) for x in src_path.read_text().splitlines() if x.strip()]
        if args.limit:
            rows = rows[:args.limit]
        en = flatten(rows)
        ts = time.perf_counter()
        hi = en_hi(en)
        back = hi_en(hi)
        secs = time.perf_counter() - ts
        hi_rows = unflatten(rows, hi, "hi")
        back_rows = unflatten(rows, back, "hi2en")
        for r in hi_rows:
            r["question_id"] = r["source_question_id"] + "-hi"
        for r in back_rows:
            r["question_id"] = r["source_question_id"] + "-hi2en"
        files = {}
        for name, data in ((f"medmcqa_{split}_hi.jsonl", hi_rows), (f"medmcqa_{split}_hi2en.jsonl", back_rows)):
            path = args.out / name
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data))
            files[name] = {"rows": len(data), "sha256": sha256(path)}
        q_idx = [i for i in range(len(en)) if i % 5 == 0]
        o_idx = [i for i in range(len(en)) if i % 5 != 0]
        score = lambda idx: round(chrf.corpus_score([back[i] for i in idx], [[en[i] for i in idx]]).score, 2)
        meta["splits"][split] = {"source": {"file": src_path.name, "sha256": sha256(src_path)},
                                 "questions": len(rows), "segments": len(en), "seconds": round(secs, 1),
                                 "chrfpp_roundtrip": {"all": score(range(len(en))), "questions": score(q_idx),
                                                      "options": score(o_idx)},
                                 "empty_hindi_segments": sum(not h.strip() for h in hi),
                                 "outputs": files}
        print(split, json.dumps(meta["splits"][split]["chrfpp_roundtrip"]), f"{secs:.0f}s", flush=True)
    meta["total_seconds"] = round(time.perf_counter() - t0, 1)
    (args.out / "translation_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(meta["splits"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
