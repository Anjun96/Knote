"""Full-text search (BM25) with CJK-aware tokenization.

Pure-stdlib implementation so the MVP runs fully offline without an
embedding provider; semantic (vector) retrieval is a later layer.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

_ASCII_WORD = re.compile(r"[a-z0-9_]+")
_CJK = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def tokenize(text: str) -> list[str]:
    """Tokenize into lowercase ASCII words + CJK bigrams/unigrams.

    CJK text has no whitespace, so we emit both unigrams and bigrams;
    bigrams improve precision, unigrams preserve recall for short queries.
    """
    text = text.casefold()
    tokens: list[str] = []
    # Replace CJK runs with a marker so ASCII splitting doesn't merge them.
    spans: list[tuple[int, int, str]] = []  # (start, end, kind)
    cjk_runs: list[tuple[int, int]] = []
    for m in _CJK.finditer(text):
        cjk_runs.append((m.start(), m.end()))
    # Collect ASCII word tokens outside CJK runs.
    pos = 0
    for start, end in cjk_runs:
        chunk = text[pos:start]
        tokens.extend(_ASCII_WORD.findall(chunk))
        run = text[start:end]
        tokens.extend(run)  # unigrams
        if len(run) >= 2:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))  # bigrams
        pos = end
    tokens.extend(_ASCII_WORD.findall(text[pos:]))
    return [t for t in tokens if t]


class BM25:
    """Okapi BM25 over a small document collection."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._docs: list[tuple[str, list[str]]] = []
        self._len: list[int] = []
        self._df: dict[str, int] = defaultdict(int)
        self._avgdl: float = 0.0

    def index(self, docs: list[tuple[str, str]]) -> None:
        """Index docs as list of (id, text)."""
        self._docs = []
        self._len = []
        self._df.clear()
        for doc_id, text in docs:
            toks = tokenize(text)
            self._docs.append((doc_id, toks))
            self._len.append(len(toks))
            for t in set(toks):
                self._df[t] += 1
        n = len(self._docs)
        self._avgdl = (sum(self._len) / n) if n else 0.0

    def search(self, query: str, k: int = 10) -> list[tuple[str, float]]:
        qtoks = tokenize(query)
        if not qtoks or not self._docs:
            return []
        n = len(self._docs)
        scores: list[float] = [0.0] * n
        for term in set(qtoks):
            df = self._df.get(term, 0)
            if df == 0:
                continue
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            qf = qtoks.count(term)
            for i, (_, toks) in enumerate(self._docs):
                tf = toks.count(term)
                if tf == 0:
                    continue
                dl = self._len[i]
                denom = tf + self.k1 * (1 - self.b + self.b * dl / self._avgdl)
                scores[i] += idf * (tf * (self.k1 + 1) / denom) * qf
        ranked = sorted(
            ((self._docs[i][0], scores[i]) for i in range(n) if scores[i] > 0),
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:k]
