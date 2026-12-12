"""Text helpers shared by grounding and the verifier: normalisation, number and date extraction."""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

_QUOTES = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "`": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"', "«": '"', "»": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
    " ": " ", " ": " ", " ": " ",
})


def normalize(text: str) -> str:
    """Whitespace collapsed; curly/straight quotes and dashes unified. Case is kept (verbatim rule)."""
    return re.sub(r"\s+", " ", (text or "").translate(_QUOTES)).strip()


# A number token: optional $, digits with optional thousands commas, optional decimals, optional %.
# Tokens glued to a letter or underscore (scope_110, S24, 5G) are not numbers.
NUM_RE = re.compile(r"(?<![\w.])(\$\s?)?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%)?(?![\w])")

WORDS = {"zero": 0, "none": 0, "one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
         "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "both": 2}


def to_decimal(token: str) -> Decimal | None:
    t = token.replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def numbers_in(text: str, words: bool = False, glued: bool = False) -> list[Decimal]:
    """Every number written in `text`: digit tokens; number words when `words`; digits glued to
    letters or underscores (ids, "12-month", "x2") too when `glued`."""
    s = normalize(text)
    out = [d for d in (to_decimal(m.group(0)) for m in NUM_RE.finditer(s)) if d is not None]
    # digits glued to letters/underscores still count as numbers of a source text (e.g. "12-month", "x2")
    if glued:
        out += [Decimal(m.group(0)) for m in re.finditer(r"\d+(?:\.\d+)?", s)]
    if words:
        out += [Decimal(WORDS[w]) for w in re.findall(r"[a-z]+", s.lower()) if w in WORDS]
    return out


def num_equal(a: Decimal, b: Decimal) -> bool:
    return Decimal(a) == Decimal(b)


MONTHS = {m: i for i, ms in enumerate([
    ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"),
    ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
    ("dec", "december")], 1) for m in ms}
# Month names must be capitalised ("May 31", not "may rise").
_MON = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
MD_RE = re.compile(_MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?\b")
DM_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"(?:,?\s+(\d{4}))?\b")


def anchor_year(month: int, day: int, as_of: date) -> date | None:
    """No default year: a date without a year is anchored to the year of `as_of`, or to the next year
    when that date would fall more than 180 days before `as_of` (texts plan forward, not back)."""
    try:
        d = date(as_of.year, month, day)
    except ValueError:
        return None
    if d < as_of - timedelta(days=180):
        try:
            d = date(as_of.year + 1, month, day)
        except ValueError:
            return None
    return d


def dates_in(text: str, as_of: date) -> list[date]:
    s = normalize(text)
    out: list[date] = []
    for m in ISO_RE.finditer(s):
        try:
            out.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    for rx, mon_i, day_i, yr_i in ((MD_RE, 1, 2, 3), (DM_RE, 2, 1, 3)):
        for m in rx.finditer(s):
            mon = MONTHS.get(m.group(mon_i).lower().rstrip("."))
            day = int(m.group(day_i))
            if not mon:
                continue
            if m.group(yr_i):
                try:
                    out.append(date(int(m.group(yr_i)), mon, day))
                except ValueError:
                    pass
            else:
                d = anchor_year(mon, day, as_of)
                if d:
                    out.append(d)
    return out


# Spans of prose that hold numbers which are not claims: dates, timestamps, durations in seconds, ordinals.
EXEMPT_RES = [
    ISO_RE,
    re.compile(_MON + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b"),
    re.compile(r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"(?:,?\s+\d{4})?\b"),
    re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\b"),  # 00:03, 0:03, 00:03.500
    re.compile(r"\b\d+(?:\.\d+)?\s?(?:s|sec|secs|second|seconds|ms)\b"),  # 3.0 s
    re.compile(r"\b\d+(?:st|nd|rd|th)\b", re.I),  # ordinals
    re.compile(r"(?<![\d$])(?<!\d[.,])\b(?:19|20)\d{2}\b(?![\d%]|[.,]\d)"),  # years ("in 2026, ...")
]


def prose_numbers(text: str) -> list[tuple[str, Decimal, int]]:
    """Numbers in prose that must be bound: (written token, value, decimals written)."""
    s = normalize(text)
    blocked = [False] * len(s)
    for rx in EXEMPT_RES:
        for m in rx.finditer(s):
            for i in range(m.start(), m.end()):
                blocked[i] = True
    out = []
    for m in NUM_RE.finditer(s):
        if any(blocked[m.start():m.end()]):
            continue
        v = to_decimal(m.group(0))
        if v is None:
            continue
        out.append((m.group(0), v, len(m.group(3)) - 1 if m.group(3) else 0))
    return out
