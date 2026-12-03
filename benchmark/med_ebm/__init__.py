"""med_ebm: medical evidence QA over PubMed abstracts, with citations.

Data contract (normalized JSONL from qiaojin/PubMedQA ``pqa_labeled``):

    {
      "id": "pubid",
      "question": "...",
      "contexts": [{"id": 1, "text": "abstract paragraph"}, ...],
      "final_decision": "yes" | "no" | "maybe",
      "long_answer": "..."            # optional expert summary
    }

The agent must answer using only the supplied abstracts and must cite the
abstract numbers that support the answer. Output protocol (parsed literally):

    Answer: <yes|no|maybe>
    Evidence: <comma-separated abstract numbers, e.g. 1, 3>

Scoring (``ebm_v1``):

    ebm_score        = 0.6 * answer_accuracy + 0.4 * citation_valid
    answer_accuracy  = 1 when the final answer line matches the gold decision
    citation_valid   = 1 when the evidence line cites >= 1 abstract and every
                       cited number exists in the task's supplied abstracts

``ebm_score`` is the primary metric used by the evolution search; the two
component metrics are retained per trajectory for diagnosis.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any

from flashrsi.benchmarks._qa import QABenchmark
from flashrsi.core import Task

_DECISIONS = ("yes", "no", "maybe")


class MedEBM(QABenchmark):
    """Medical evidence QA: final decision + abstract-level citations."""

    name = "med_ebm"
    description = "Medical evidence QA (PubMed abstracts): yes/no/maybe + citations."
    primary_metric = "ebm_score"
    _default_scoring = "ebm_v1"
    _scoring_modes = ("ebm_v1",)
    metadata = MappingProxyType(
        {
            "source": "local normalized JSONL (qiaojin/PubMedQA pqa_labeled)",
            "revision": "med_ebm-2.0",
            "answer_protocol": "decision_plus_citation_v1",
            "data_license": "PubMedQA research use; follow upstream license",
        }
    )

    # ------------------------------------------------------------------ tasks
    @classmethod
    def _task_from_row(cls, row: Mapping[str, Any], source_split: str) -> Task:
        question = row.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"med_ebm row {row.get('id')!r} has no question")
        contexts = row.get("contexts")
        if not isinstance(contexts, Sequence) or isinstance(contexts, (str, bytes)):
            raise ValueError(f"med_ebm row {row.get('id')!r} contexts must be a list")
        paragraphs = []
        for item in contexts:
            if not isinstance(item, Mapping):
                raise ValueError("med_ebm context entries must be objects")
            pid = item.get("id")
            text = item.get("text")
            if not isinstance(pid, int) or not isinstance(text, str) or not text.strip():
                raise ValueError("med_ebm context needs integer id and nonempty text")
            paragraphs.append((pid, text.strip()))
        if not paragraphs:
            raise ValueError(f"med_ebm row {row.get('id')!r} has no abstracts")
        decision = str(row.get("final_decision") or "").strip().lower()
        if decision not in _DECISIONS:
            raise ValueError(f"med_ebm row {row.get('id')!r} bad decision: {decision!r}")

        evidence = "\n\n".join(f"[{pid}] {text}" for pid, text in paragraphs)
        prompt = (
            "You are a medical evidence assistant. Answer the clinical question "
            "using ONLY the supplied PubMed abstracts.\n\n"
            f"Question:\n{question.strip()}\n\n"
            f"Abstracts:\n{evidence}\n\n"
            "Instructions:\n"
            "- Decide whether the abstracts support the question's claim: "
            "yes / no / maybe.\n"
            "- Cite the abstract numbers that actually support your answer.\n"
            "- Base every claim on the abstracts; do not use outside knowledge.\n"
            "End with exactly two lines:\n"
            "Answer: <yes|no|maybe>\n"
            "Evidence: <comma-separated abstract numbers, e.g. 1, 3>"
        )
        raw_id = row.get("id")
        task_id = str(raw_id).strip() if raw_id is not None else hashlib.sha256(
            question.casefold().encode()
        ).hexdigest()[:16]
        metadata = {
            "answers": (decision,),
            "source_split": source_split,
            "context_ids": tuple(pid for pid, _ in paragraphs),
            "question_checksum": hashlib.sha256(
                re.sub(r"\s+", " ", question).strip().casefold().encode()
            ).hexdigest(),
        }
        if isinstance(row.get("long_answer"), str) and row["long_answer"].strip():
            metadata["long_answer"] = row["long_answer"].strip()
        return Task(
            task_id=task_id,
            question=prompt,
            ground_truth=decision,
            env="supplied_context",
            metadata=metadata,
        )

    # ----------------------------------------------------------------- scoring
    @staticmethod
    def _parse(text: str) -> tuple[str | None, list[int] | None]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        decision = None
        evidence = None
        for line in reversed(lines):
            match = re.fullmatch(r"(?i)answer\s*:\s*(yes|no|maybe)\.?", line)
            if match and decision is None:
                decision = match.group(1).lower()
            match = re.fullmatch(r"(?i)evidence\s*:\s*(.*)", line)
            if match and evidence is None:
                raw = match.group(1)
                nums = [int(n) for n in re.findall(r"\d+", raw)]
                evidence = nums
            if decision is not None and evidence is not None:
                break
        return decision, evidence

    def _score(self, prediction: str, task: Task) -> dict[str, float]:
        decision, evidence = self._parse(prediction)
        answer_ok = float(decision == task.ground_truth)
        context_ids = set(task.metadata["context_ids"])
        citation_ok = float(
            bool(evidence) and all(pid in context_ids for pid in evidence)
        )
        return {
            "ebm_score": 0.6 * answer_ok + 0.4 * citation_ok,
            "answer_accuracy": answer_ok,
            "citation_valid": citation_ok,
        }

    def _zero_scores(self) -> dict[str, float]:
        return {"ebm_score": 0.0, "answer_accuracy": 0.0, "citation_valid": 0.0}


__all__ = ["MedEBM"]