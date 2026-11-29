"""Searchable page text for grounding (S4): "is this value really printed on the page, and where?"

Built from visible text-layer spans (native pages) and OCR boxes (scanned pages). Hidden and
covered text is never included, so a value that only exists in hidden text is ungrounded.

Search runs on a compact, folded copy of the text (letters/digits only, look-alikes mapped,
case folded), so 'Invoice number: MOS-5560', OCR's 'Invoicenumber:MOS-5560' and a model's
'MOS-5560' all line up. Every compact character remembers where it came from, so a match can
return the page, the box and the page's ORIGINAL characters (which may contain a Cyrillic 'а').
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..normalize import compact, fold_char, parse_amount


@dataclass
class Segment:
    page: int
    text: str
    bbox: tuple[float, float, float, float]
    source: str                  # "text layer" | "ocr"
    score: float = 1.0           # OCR recognition score


@dataclass
class Match:
    text: str                    # the page's original characters
    page: int
    bbox: tuple[float, float, float, float]
    source: str
    exact: bool = True
    score: float = 100.0

    def where(self) -> dict:
        return {"page": self.page, "bbox": [round(v, 1) for v in self.bbox], "source": self.source,
                "match": "exact" if self.exact else (
                    "same printed number, one digit read differently" if self.score < 0
                    else f"approximate ({self.score:.0f}%)")}


@dataclass
class NumberToken:
    value: float
    digits: str
    text: str
    segment: int


_NUM = re.compile(r"(?<![\w])\(?\$?\s?(\d[\d,.]*\d|\d)\)?")


class PageText:
    def __init__(self, segments: list[Segment]):
        self.segments = segments
        chars: list[str] = []
        self._pos: list[tuple[int, int]] = []
        for si, seg in enumerate(segments):
            for ci, ch in enumerate(seg.text):
                for k in fold_char(ch):
                    if k.isalnum():
                        chars.append(k)
                        self._pos.append((si, ci))
            chars.append(" ")                      # segment boundary: no match spans two boxes...
            self._pos.append((si, len(seg.text)))
        self.compact = "".join(chars)
        self._search = self.compact.replace(" ", "")   # ...except via _search (line wraps)
        self._search_pos = [p for c, p in zip(self.compact, self._pos) if c != " "]
        self.numbers: list[NumberToken] = []
        for si, seg in enumerate(segments):
            for m in _NUM.finditer(seg.text):
                v = parse_amount(m.group(0))
                if v is not None:
                    self.numbers.append(NumberToken(v, re.sub(r"\D", "", m.group(1)), m.group(0), si))

    @property
    def empty(self) -> bool:
        return not self.segments

    # ------------------------------------------------------------------ text search
    def find(self, text: str | None) -> Match | None:
        needle = compact(text)
        if not needle:
            return None
        i = self._search.find(needle)
        if i < 0:
            return None
        return self._match(i, i + len(needle), exact=True)

    def find_fuzzy(self, text: str | None, min_score: float = 90.0) -> Match | None:
        """Approximate match, used only on OCR text (an OCR misread of one letter in a name)."""
        needle = compact(text)
        if len(needle) < 6 or not self._search:
            return None
        al = fuzz.partial_ratio_alignment(needle, self._search, score_cutoff=min_score)
        if al is None:
            return None
        return self._match(al.dest_start, al.dest_end, exact=False, score=al.score)

    def _match(self, a: int, b: int, exact: bool, score: float = 100.0) -> Match:
        pos = self._search_pos[a:b]
        segs = sorted({si for si, _ in pos})
        parts = []
        for si in segs:
            cis = [ci for s, ci in pos if s == si]
            parts.append(self.segments[si].text[min(cis):max(cis) + 1])
        boxes = [self.segments[si].bbox for si in segs]
        bbox = (min(x[0] for x in boxes), min(x[1] for x in boxes),
                max(x[2] for x in boxes), max(x[3] for x in boxes))
        first = self.segments[segs[0]]
        return Match(" ".join(parts), first.page, bbox, first.source, exact, score)

    # ------------------------------------------------------------------ number search
    def number_reading(self, value: float | None, source_text: str | None = None
                       ) -> tuple[float | None, Match | None]:
        """What does the page say at the spot the model read `value` from?

        Exact: some number on the page equals the value. Otherwise, a number whose digits differ
        from the model's in exactly one position (same length) is the same printed amount read
        differently (a smudged 5 read as 6): return the page's reading of it."""
        if value is None:
            return None, None
        for t in self.numbers:
            if abs(t.value - value) < 0.005:
                return t.value, self._token_match(t)
        digits = re.sub(r"\D", "", source_text or "") or re.sub(r"\D", "", f"{value:.2f}")
        near = [t for t in self.numbers if len(t.digits) == len(digits) and len(digits) >= 3
                and sum(x != y for x, y in zip(t.digits, digits)) == 1]
        values = {round(t.value, 2) for t in near}
        if len(values) == 1:
            return near[0].value, self._token_match(near[0], exact=False)
        return None, None

    def has_number(self, value: float | None) -> Match | None:
        if value is None:
            return None
        for t in self.numbers:
            if abs(t.value - value) < 0.005:
                return self._token_match(t)
        return None

    def _token_match(self, t: NumberToken, exact: bool = True) -> Match:
        seg = self.segments[t.segment]
        return Match(t.text.strip(), seg.page, seg.bbox, seg.source, exact, 100.0 if exact else -1.0)
