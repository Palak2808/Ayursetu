"""The six-step workflow from the proposal:

01 user input → 02 query understanding → 03 classical retrieval → 04 source mapping
→ 05 context assembly → 06 AI response, followed by citation verification.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from . import db
from .config import settings
from .llm import extractive
from .llm.backends import Generator, clean_output, make_generator
from .llm.prompts import ABSTAIN_TOKEN, build_prompt
from .retrieval.hybrid import Retriever
from .retrieval.query import analyse
from .safety import guard
from .safety.verifier import verify

log = logging.getLogger(__name__)

DISCLAIMER = ("Educational reference tool built only from the uploaded books. Not a substitute for diagnosis or treatment "
              "by a qualified Ayurveda practitioner. Text was read from scanned pages by OCR; records marked 'unverified' "
              "have not yet been checked against the printed page by an expert reviewer.")


def _yoga_summary(pid: str) -> str:
    """Ingredient line for formulations linked to a passage, added to its context block."""
    ents = db.passage_entities(pid)
    out = []
    for y in ents["yogas"]:
        yoga = db.get_yoga(y["id"])
        if yoga and yoga["ingredients"]:
            out.append(f"Formulation {yoga['name']}: ingredients " + ", ".join(i["dravya"] for i in yoga["ingredients"]))
    return "; ".join(out)


def _relabel(answer: str, sources: list[tuple[str, dict[str, Any]]]) -> tuple[str, list[tuple[str, dict[str, Any]]]]:
    """Renumber [S#] markers in order of first appearance and reorder sources to match.
    Sources the answer did not cite are dropped from the cards."""
    import re

    order: list[str] = []
    for m in re.finditer(r"\[S(\d+)\]", answer):
        lab = f"S{m.group(1)}"
        if lab not in order:
            order.append(lab)
    by_label = dict(sources)
    order = [lab for lab in order if lab in by_label]
    if not order:
        return answer, sources
    mapping = {old: f"S{i}" for i, old in enumerate(order, start=1)}
    answer = re.sub(r"\[S(\d+)\]", lambda m: f"[{mapping.get('S' + m.group(1), 'S' + m.group(1))}]", answer)
    return answer, [(mapping[old], by_label[old]) for old in order]


class Pipeline:
    def __init__(self) -> None:
        self.retriever = Retriever()
        self.generator: Generator | None = None
        self.backend_name = "extractive"

    def load(self) -> "Pipeline":
        self.retriever.load()
        self.generator = make_generator()
        self.backend_name = self.generator.name if self.generator else "extractive"
        return self

    def reload_index(self) -> None:
        self.retriever.load()

    # ------------------------------------------------------------------ main entry
    def answer(self, query: str, log_it: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        query = (query or "").strip()
        safety = guard.classify(query)
        qa = analyse(query, self.retriever.dictionary)
        result: dict[str, Any] = {
            "query": query, "analysis": qa.as_dict(), "safety": {"flag": safety.flag, "message": safety.message},
            "abstained": False, "abstain_reason": None, "answer": "", "answer_mode": "", "sources": [],
            "verification": None, "retrieval": [], "evidence": None, "backend": self.backend_name,
            "disclaimer": DISCLAIMER,
        }

        if safety.flag == "emergency":
            result.update(abstained=True, abstain_reason="emergency", answer=safety.message, answer_mode="safety")
            return self._finish(result, t0, log_it)

        # 03–04 retrieval + source mapping
        rr = self.retriever.retrieve(qa)
        result["retrieval"] = [h.summary() for h in rr.hits]
        result["evidence"] = rr.evidence.__dict__
        if not rr.evidence.sufficient:
            result.update(abstained=True, abstain_reason=rr.evidence.reason, answer_mode="abstain",
                          answer=("**Insufficient evidence.** " + rr.evidence.detail +
                                  " The assistant only answers from indexed classical passages, so it will not guess."))
            return self._finish(result, t0, log_it)

        sources: list[tuple[str, dict[str, Any]]] = []
        for i, h in enumerate(rr.hits, start=1):
            p = dict(h.passage)
            p["yoga_summary"] = _yoga_summary(p["id"])
            sources.append((f"S{i}", p))
        by_label = dict(sources)

        # 05–06 generation (model) or extractive composition
        answer, mode, report = "", "", None
        use_model = self.generator is not None and safety.flag == "none"
        if use_model:
            prompt, used = build_prompt(query, sources)
            try:
                raw = clean_output(self.generator.generate(prompt))
            except Exception as e:  # model unavailable → still answer, from the database
                log.exception("Generation failed")
                raw, result["generation_error"] = "", str(e)
            if raw and ABSTAIN_TOKEN in raw:
                result.update(abstained=True, abstain_reason="model_abstained", answer_mode="abstain",
                              answer="**Insufficient evidence.** The model judged that the retrieved passages do not answer this question.")
                result["sources"] = self._source_cards(sources)
                return self._finish(result, t0, log_it)
            if raw:
                report = verify(raw, {lab: by_label[lab] for lab in used})
                if report.passed:
                    answer, mode = raw, "model_verified"
                else:
                    result["rejected_model_answer"] = raw
        if not answer:
            answer = extractive.compose(qa, sources)
            mode = "extractive_fallback" if use_model else "extractive"
            ext_report = verify(answer, by_label)
            if report is None:
                report = ext_report
            report_dict = report.as_dict()
            # The extractive answer is assembled from database fields, so it is grounded by construction.
            report_dict.update(cited_labels=ext_report.cited_labels,
                               grounded_by_construction=True,
                               status=("fallback_after_failed_check" if mode == "extractive_fallback" else "grounded_by_construction"))
            result["verification"] = report_dict
        else:
            result["verification"] = report.as_dict() | {"grounded_by_construction": False}

        if rr.evidence.unmatched_terms:
            answer = (f"_Not found in any indexed passage: {', '.join(rr.evidence.unmatched_terms)}. "
                      "The references below match the other terms of your question only._\n\n" + answer)
        answer, sources = _relabel(answer, sources)
        if result.get("verification"):
            result["verification"]["label_map_applied"] = True
        if safety.flag == "personal_medical":
            answer = f"> {safety.message}\n\n" + answer
        result.update(answer=answer, answer_mode=mode, sources=self._source_cards(sources))
        return self._finish(result, t0, log_it)

    # ------------------------------------------------------------------ helpers
    def _source_cards(self, sources: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        cards = []
        for label, p in sources:
            ents = db.passage_entities(p["id"])
            cards.append({
                "label": label, "id": p["id"], "citation": p["citation"], "short_citation": p["short_citation"],
                "text_name": p["text_name"], "sthana": p["sthana"], "adhyaya": p["adhyaya"],
                "adhyaya_title": p["adhyaya_title"], "shloka_start": p["shloka_start"], "shloka_end": p["shloka_end"],
                "sanskrit": p["sanskrit"], "translit": p["translit"], "hindi": p["hindi"], "english": p["english"],
                "interpretation": p["interpretation"], "interpretation_source": p["interpretation_source"],
                "verification_status": p["verification_status"], "edition": p["edition"], "page": p["page"],
                "book_page": p.get("book_page"), "pada": p.get("pada"), "translation_lang": p.get("translation_lang"),
                "extraction_method": p["extraction_method"], "notes": p["notes"],
                "diseases": ents["diseases"], "yogas": ents["yogas"],
            })
        return cards

    def _finish(self, result: dict[str, Any], t0: float, log_it: bool) -> dict[str, Any]:
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        if log_it:
            try:
                db.log_answer({
                    "query": result["query"], "intent": ",".join(result["analysis"]["intents"]),
                    "safety_flag": result["safety"]["flag"], "retrieved": result["retrieval"],
                    "answer": result["answer"], "verifier": result["verification"] or {},
                    "backend": result["backend"], "abstained": result["abstained"],
                })
            except Exception:
                log.exception("Audit log write failed")
        return result


_pipeline: Pipeline | None = None


def get_pipeline() -> Pipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = Pipeline().load()
    return _pipeline


def reset_pipeline() -> None:
    global _pipeline
    _pipeline = None
