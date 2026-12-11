"""Transparent BM25 scoring and lexical helpers.

PostgreSQL's ``ts_rank_cd`` is **not** BM25. This module implements BM25 itself
(k1 = 1.2, b = 0.75) over a candidate set, so the reported lexical score is a
real BM25 score with IDF, term frequency and document-length normalisation.

The corpus statistics come from the candidate pool that full-text search already
selected. That is an approximation: IDF is computed over candidates, not over
every chunk in the workspace. It is documented as such and keeps the query
bounded instead of scanning the table.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence

#: Tokens keep internal ``-``, ``_``, ``.`` and ``/`` so product codes, error
#: codes and technical identifiers survive tokenisation.
TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.\-/]*")
IDENTIFIER_PATTERN = re.compile(r"[_\-/.]|\d")

STOPWORDS: frozenset[str] = frozenset(
    [
        "a", "an", "and", "are", "as", "at", "be", "been", "by", "can", "could", "did",
        "do", "does", "for", "from", "had", "has", "have", "how", "i", "if", "in",
        "into", "is", "it", "its", "me", "my", "of", "on", "or", "our", "should",
        "so", "than", "that", "the", "their", "them", "then", "there", "these",
        "they", "this", "those", "to", "was", "we", "were", "what", "when", "where",
        "which", "who", "why", "will", "with", "would", "you", "your",
    ]
)


def tokenize(text: str) -> list[str]:
    """Return lowercase lexical tokens, preserving identifier characters.

    A trailing ``.``, ``-``, ``_`` or ``/`` is punctuation, not part of the token,
    so ``ERR_CONN_7781.`` becomes ``err_conn_7781``. Internal separators are kept.
    """
    tokens: list[str] = []
    for raw in TOKEN_PATTERN.findall((text or "").lower()):
        cleaned = raw.rstrip(".-_/")
        if cleaned:
            tokens.append(cleaned)
    return tokens


def query_terms(text: str) -> list[str]:
    """Extract meaningful, de-duplicated query terms in first-seen order."""
    seen: set[str] = set()
    terms: list[str] = []
    for token in tokenize(text):
        if token in STOPWORDS or len(token) < 2 or token in seen:
            continue
        seen.add(token)
        terms.append(token)
    return terms


def extract_phrases(text: str) -> list[str]:
    """Return quoted segments, which are treated as exact phrases."""
    phrases: list[str] = []
    for match in re.finditer(r'"([^"]{2,120})"', text or ""):
        phrase = " ".join(tokenize(match.group(1)))
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    return phrases


def is_identifier(token: str) -> bool:
    return bool(IDENTIFIER_PATTERN.search(token))


def matched_terms(terms: Iterable[str], text: str) -> list[str]:
    """Return query terms that really occur in *text* (no stemming, no guessing)."""
    tokens = set(tokenize(text))
    return [term for term in terms if term in tokens]


def matched_phrases(phrases: Iterable[str], text: str) -> list[str]:
    """Return phrases whose token sequence occurs contiguously in *text*."""
    tokens = tokenize(text)
    joined = " " + " ".join(tokens) + " "
    return [phrase for phrase in phrases if f" {phrase} " in joined]


class Bm25Scorer:
    """Okapi BM25 over one candidate set, with optional exact-match bonuses."""

    def __init__(self, *, k1: float = 1.2, b: float = 0.75, identifier_bonus: float = 0.15):
        if k1 <= 0:
            raise ValueError("k1 must be positive")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must be between 0 and 1")
        if identifier_bonus < 0:
            raise ValueError("identifier_bonus must not be negative")
        self.k1 = k1
        self.b = b
        self.identifier_bonus = identifier_bonus

    def score_corpus(
        self,
        terms: Sequence[str],
        tokenized_documents: Sequence[Sequence[str]],
    ) -> list[float]:
        """Score every document against the terms; the result matches input order."""
        if not terms or not tokenized_documents:
            return [0.0 for _ in tokenized_documents]

        total = len(tokenized_documents)
        lengths = [len(document) for document in tokenized_documents]
        average_length = sum(lengths) / total if total else 0.0
        unique_terms = list(dict.fromkeys(terms))
        document_frequency = {
            term: sum(1 for document in tokenized_documents if term in document)
            for term in unique_terms
        }
        idf = {
            term: math.log(1 + (total - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
            for term in unique_terms
        }

        scores: list[float] = []
        for document, length in zip(tokenized_documents, lengths, strict=True):
            frequencies = Counter(token for token in document if token in idf)
            normalisation = self.k1 * (1 - self.b + self.b * (length / (average_length or 1.0)))
            score = 0.0
            for term, frequency in frequencies.items():
                score += idf[term] * (frequency * (self.k1 + 1)) / (frequency + normalisation)
            scores.append(score)
        return [round(score, 6) for score in scores]


__all__ = [
    "STOPWORDS",
    "Bm25Scorer",
    "extract_phrases",
    "is_identifier",
    "matched_phrases",
    "matched_terms",
    "query_terms",
    "tokenize",
]
