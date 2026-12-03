#!/usr/bin/env python3
"""Build pubmedqa (evidence-citing) data from qiaojin/PubMedQA.

Source: qiaojin/PubMedQA ``pqa_labeled`` (1k expert-labelled PubMed abstracts).
Each row: question + N abstract paragraphs (the evidence) + final decision
(yes/no/maybe) + expert long answer.

Output (default ``examples/data/pubmedqa/``):
    dev.jsonl / test.jsonl  (seeded, disjoint halves of the labelled set)

Row format consumed by pubmedqa benchmark:
    {"id", "question",
     "contexts": [{"id": 1, "text": "..."}, ...],
     "final_decision": "yes|no|maybe",
     "long_answer": "...", "reasoning": [...]}

Usage (repository root, project venv):
    HTTPS_PROXY=http://127.0.0.1:7890 python scripts/fetch_pubmedqa_data.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download

HF_REPO = "qiaojin/PubMedQA"
HF_FILE = "pqa_labeled/train-00000-of-00001.parquet"


def _row(record: dict) -> dict | None:
    contexts = record.get("context") or {}
    texts = contexts.get("contexts") if isinstance(contexts, dict) else None
    if not isinstance(texts, list) or not texts:
        return None
    paragraphs = [
        {"id": index + 1, "text": text.strip()}
        for index, text in enumerate(texts)
        if isinstance(text, str) and text.strip()
    ]
    if not paragraphs:
        return None
    decision = str(record.get("final_decision") or "").strip().lower()
    if decision not in ("yes", "no", "maybe"):
        return None
    question = record.get("question")
    if not isinstance(question, str) or not question.strip():
        return None
    return {
        "id": str(record.get("pubid")),
        "question": question.strip(),
        "contexts": paragraphs,
        "final_decision": decision,
        "long_answer": str(record.get("long_answer") or "").strip(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="examples/data/pubmedqa")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--parquet",
        default=None,
        help="local pqa_labeled parquet (skip Hugging Face download)",
    )
    args = parser.parse_args()

    if args.parquet:
        path = args.parquet
    else:
        path = hf_hub_download(
            repo_id=HF_REPO, repo_type="dataset", filename=HF_FILE
        )
    table = pq.read_table(path).to_pylist()
    rows = [row for record in table if (row := _row(record)) is not None]
    rows.sort(key=lambda row: hashlib.sha256(f"{args.seed}:{row['id']}".encode()).digest())
    half = len(rows) // 2
    dev, test = rows[:half], rows[half : half * 2]
    if not dev or not test:
        raise SystemExit(f"not enough labelled rows: {len(rows)}")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, part in (("dev", dev), ("test", test)):
        target = out_dir / f"{name}.jsonl"
        with target.open("w", encoding="utf-8") as stream:
            for row in part:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{name}: {len(part)} rows -> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())