"""A small keyword retriever: a passage scores as the share of question terms it contains.

Text is normalized to Unicode NFC first, so Vietnamese typed or copied in decomposed form (NFD,
common on macOS and in PDFs) matches the same words, and terms match whole words only.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

_WORD = re.compile(r"\w+")  # \w is Unicode-aware, so Vietnamese letters are included.
MIN_TERM_LENGTH = 3


def normalize(text: str, *, casefold: bool = True) -> str:
    text = unicodedata.normalize("NFC", text)
    return text.casefold() if casefold else text


def tokens(text: str) -> list[str]:
    """All words of ``text``, normalized and case-folded."""
    return _WORD.findall(normalize(text))


def terms(question: str) -> set[str]:
    return {term for term in tokens(question) if len(term) >= MIN_TERM_LENGTH}


def _counts(passage: dict) -> Counter:
    counts = passage.get("counts")
    if counts is None:
        counts = passage["counts"] = Counter(tokens(passage["text"]))
    return counts


def _passage_key(question_terms: set[str], passage: dict) -> tuple[float, int]:
    counts = _counts(passage)
    hits = sum(1 for term in question_terms if term in counts)
    value = round(hits / max(1, len(question_terms)), 3)
    occurrences = sum(counts[term] for term in question_terms) if value > 0 else 0
    return value, occurrences


def score(question: str, text: str) -> float:
    return _passage_key(terms(question), {"text": text})[0]


def passages(document: dict) -> list[dict]:
    """The searchable parts of a document: its PDF pages when ingested, otherwise the whole text."""
    if not document.get("passages"):
        document["passages"] = [{"page": None, "text": document["text"]}]
    return document["passages"]


def rank(question: str, documents: list[dict], limit: int | None = None) -> list[tuple[dict, float, dict]]:
    """Return (document, score, best passage) for documents with a positive score, best first.

    A document scores as its best passage (page). Ties are broken by how often the question terms
    occur, so a document about the topic ranks above one that only mentions it once.
    Only pass documents the user may read: ranking looks at their content.
    """
    question_terms = terms(question)
    scored = []
    for document in documents:
        best = max(passages(document), key=lambda passage: _passage_key(question_terms, passage))
        value, occurrences = _passage_key(question_terms, best)
        if value > 0:
            scored.append((document, value, occurrences, best))
    scored.sort(key=lambda item: (item[1], item[2]), reverse=True)
    ranked = [(document, value, best) for document, value, _, best in scored]
    return ranked if limit is None else ranked[:limit]


def title_matches(question: str, document: dict) -> bool:
    """Whether the question names the document's title. Only the title is read, never the content."""
    title_terms = document.get("title_terms")
    if title_terms is None:
        title_terms = frozenset(tokens(document["title"]))
    return bool(terms(question) & title_terms)


def excerpt(text: str, length: int = 360) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    return clean[:length] + ("..." if len(clean) > length else "")
