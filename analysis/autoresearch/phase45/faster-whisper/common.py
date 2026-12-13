"""Shared helpers: text normalisation and word error rate (Levenshtein over words)."""
from __future__ import annotations

import re

_NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
        "8": "eight", "9": "nine", "10": "ten"}


def norm_words(text: str) -> list[str]:
    t = re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("’", "'"))
    return [_NUM.get(w, w) for w in t.split()]


def wer(ref: str, hyp: str) -> tuple[float, int, int]:
    """(wer, edits, ref_words). Empty reference: wer = 0 if hyp empty else 1."""
    r, h = norm_words(ref), norm_words(hyp)
    if not r:
        return (0.0 if not h else 1.0), len(h), 0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r), d[len(h)], len(r)
