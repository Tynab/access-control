"""A tiny keyword retriever: the score is the share of question terms found in a document."""

from __future__ import annotations

import re

_TERM = re.compile(r"\w+")  # \w is Unicode-aware, so Vietnamese letters are included.
MIN_TERM_LENGTH = 3


def terms(question: str) -> set[str]:
    return {term for term in _TERM.findall(question.lower()) if len(term) >= MIN_TERM_LENGTH}


def _score_terms(question_terms: set[str], text_lower: str) -> float:
    hits = sum(1 for term in question_terms if term in text_lower)
    return round(hits / max(1, len(question_terms)), 3)


def score(question: str, text: str) -> float:
    return _score_terms(terms(question), text.lower())


def rank(question: str, documents: list[dict], limit: int | None = None) -> list[tuple[dict, float]]:
    """Return (document, score) pairs with a positive score, best first."""
    question_terms = terms(question)
    scored = []
    for document in documents:
        value = _score_terms(question_terms, document.get("search_text") or document["text"].lower())
        if value > 0:
            scored.append((document, value))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored if limit is None else scored[:limit]


def excerpt(text: str, length: int = 360) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    return clean[:length] + ("..." if len(clean) > length else "")
