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
    """Return (document, score) pairs with a positive score, best first.

    Ties are broken by how often the question terms occur, so a document that is about the
    topic ranks above one that only mentions it once.
    """
    question_terms = terms(question)
    scored = []
    for document in documents:
        text_lower = document.get("search_text") or document["text"].lower()
        value = _score_terms(question_terms, text_lower)
        if value > 0:
            occurrences = sum(text_lower.count(term) for term in question_terms)
            scored.append((document, value, occurrences))
    scored.sort(key=lambda item: (item[1], item[2]), reverse=True)
    ranked = [(document, value) for document, value, _ in scored]
    return ranked if limit is None else ranked[:limit]


def excerpt(text: str, length: int = 360) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    return clean[:length] + ("..." if len(clean) > length else "")
