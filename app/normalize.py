"""Turn the many ways an invoice prints a value into one comparable form.

Pure functions, no I/O. Used by S4 (grounding / normalising) and by every later stage that
compares the invoice with reference data (vendor names, PO numbers, invoice numbers).
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

# ----------------------------------------------------------------------------- look-alikes
# Characters that render (almost) identically to a Latin letter. Mapped to a "skeleton" for
# COMPARISON only; the original characters are always kept so S6 can flag them (R34).
CONFUSABLES = {
    # Cyrillic
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c",
    "т": "t", "у": "y", "х": "x", "ѕ": "s", "і": "i", "ї": "i", "ј": "j", "ԁ": "d", "ԛ": "q",
    "ԝ": "w", "ь": "b",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "У": "Y", "Х": "X", "Ѕ": "S", "І": "I", "Ј": "J",
    # Greek
    "α": "a", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u",
    "χ": "x", "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M",
    "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
}


def fold_char(ch: str) -> str:
    """Comparison form of one character: look-alikes mapped, accents dropped, case folded."""
    ch = CONFUSABLES.get(ch, ch)
    decomposed = unicodedata.normalize("NFKD", ch)
    base = "".join(c for c in decomposed if not unicodedata.combining(c))
    return base.casefold()


def skeleton(text: str) -> str:
    return "".join(fold_char(c) for c in text)


def compact(text: str | None) -> str:
    """Letters and digits only, folded. 'Halden Manufacturing Inc.' -> 'haldenmanufacturinginc'."""
    if not text:
        return ""
    return "".join(c for c in skeleton(text) if c.isalnum())


def scripts_in(word: str) -> set[str]:
    """Unicode scripts of the letters in a word: {'LATIN'}, {'LATIN', 'CYRILLIC'}, ..."""
    out = set()
    for ch in word:
        if ch.isalpha():
            name = unicodedata.name(ch, "")
            out.add(name.split(" ")[0] if name else "UNKNOWN")
    return out


def mixed_script_words(text: str) -> list[dict]:
    """Words that mix alphabets (e.g. Latin + Cyrillic). Never happens in a genuine name."""
    found = []
    for word in re.findall(r"\w+", text or ""):
        s = scripts_in(word)
        if len(s) > 1:
            odd = [{"char": c, "unicode": f"U+{ord(c):04X}", "name": unicodedata.name(c, "?")}
                   for c in word if c.isalpha() and not unicodedata.name(c, "").startswith("LATIN")]
            found.append({"word": word, "scripts": sorted(s), "foreign_chars": odd})
    return found


# ----------------------------------------------------------------------------- amounts
def parse_amount(text) -> float | None:
    """'$1,234.56' / '1.234,56' / '(12.00)' / 'USD 12' / '12.00-' -> float. None if not a number."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    negative = (s.startswith("(") and s.endswith(")")) or s.endswith("-") or s.startswith("-")
    s = re.sub(r"[^\d.,]", "", s)
    if not s or not any(c.isdigit() for c in s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):           # 1.234,56  (European)
            s = s.replace(".", "").replace(",", ".")
        else:                                      # 1,234.56
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 else head.replace(",", "") + "." + tail
    elif s.count(".") > 1:                         # 1.234.567 (European thousands)
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if negative else v


def money(v: float | None) -> str:
    return "n/a" if v is None else f"${v:,.2f}"


def close(a: float | None, b: float | None, tol: float = 0.005) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def normalise_rate(v: float | None) -> float | None:
    """Models return 0.08 or 8 for 8 %."""
    if v is None:
        return None
    return v / 100 if v > 1 else v


# ----------------------------------------------------------------------------- dates
_MONTHS = {m.lower(): i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def _month(word: str) -> int | None:
    w = word.lower().strip(".")
    if w.startswith("sept"):
        return 9
    return _MONTHS.get(w[:3]) if len(w) >= 3 else None


def parse_date(text: str | None, day_first: bool = False) -> tuple[dt.date | None, bool]:
    """Returns (date, ambiguous). 'ambiguous' means a numeric date like 03/04/2026 that could be
    read either way; `day_first` (vendor locale) decides, and the caller should say so."""
    if not text:
        return None, False
    s = str(text).strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)                       # 2026-11-23
    if m:
        return _mk(int(m[1]), int(m[2]), int(m[3])), False
    m = re.search(r"(\d{1,2})\s*[-/ .]?\s*([A-Za-z]{3,9})\.?\s*[-/ ,.]?\s*(\d{4})", s)  # 23-NOV-2026, 24 November 2026
    if m and _month(m[2]):
        return _mk(int(m[3]), _month(m[2]), int(m[1])), False
    m = re.search(r"([A-Za-z]{3,9})\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(\d{4})", s)  # November 23, 2026
    if m and _month(m[1]):
        return _mk(int(m[3]), _month(m[1]), int(m[2])), False
    m = re.search(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", s)             # 11/23/2026, 23.11.2026
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        y = y + 2000 if y < 100 else y
        if a > 12:
            return _mk(y, b, a), False
        if b > 12:
            return _mk(y, a, b), False
        ambiguous = a != b
        return (_mk(y, b, a) if day_first else _mk(y, a, b)), ambiguous
    return None, False


def _mk(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


# ----------------------------------------------------------------------------- identifiers
_INV_PREFIX = re.compile(r"^\s*(?:INVOICE|INV)(?=[\s\-#:./_]|\d)[\s\-#:./_]*", re.I)
_NO_PREFIX = re.compile(r"^\s*(?:NO|NUMBER|NUM|NR)\b[\s.:#]*", re.I)


def norm_invoice_no(text: str | None) -> str | None:
    """'INV-0042', 'INV 42', '#42', 'Invoice No. 42' -> '42'; 'INV-CW-8812' and 'CW8812' -> 'CW8812'."""
    if not text:
        return None
    s = skeleton(str(text)).upper().strip()
    s = _INV_PREFIX.sub("", s)
    s = _NO_PREFIX.sub("", s)
    s = re.sub(r"[^A-Z0-9]", "", s)
    s = re.sub(r"(?<=[A-Z])0+(?=\d)", "", s)       # CW0042 -> CW42
    s = s.lstrip("0") or ("0" if s else "")
    return s or None


def norm_ref(text: str | None) -> str | None:
    """PO / delivery references: 'PO-1002', 'po 1002' -> 'PO1002'."""
    if not text:
        return None
    s = re.sub(r"[^A-Z0-9]", "", skeleton(str(text)).upper())
    return s or None


def norm_po(text: str | None) -> str | None:
    """Like norm_ref, but a bare number gets the PO prefix: '1002' -> 'PO1002'."""
    s = norm_ref(text)
    if s and s.isdigit():
        s = "PO" + s
    return s


def norm_tax_id(text: str | None) -> str | None:
    if not text:
        return None
    s = re.sub(r"[^0-9A-Z]", "", str(text).upper())
    return s or None


def norm_account(text: str | None) -> str | None:
    if not text:
        return None
    s = re.sub(r"[^0-9A-Z]", "", str(text).upper())
    return s or None


_SUFFIXES = {"llc", "inc", "incorporated", "co", "company", "corp", "corporation", "ltd", "limited",
             "plc", "gmbh", "lp", "llp", "the"}


def norm_company(text: str | None) -> str:
    """'Apex Industrial Supply LLC' / 'APEX INDUSTRIAL SUPPLY, L.L.C.' -> 'apex industrial supply'."""
    if not text:
        return ""
    s = skeleton(text)
    s = re.sub(r"\b([a-z])\.(?=[a-z]\.)", r"\1", s)   # l.l.c. -> llc
    s = s.replace(".", "")
    words = [w for w in re.split(r"[^a-z0-9&]+", s) if w]
    while words and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(w for w in words if w != "the")


def norm_text(text: str | None) -> str:
    return " ".join(re.split(r"\W+", skeleton(text or ""))).strip()


# ----------------------------------------------------------------------------- misc fields
def norm_currency(text: str | None) -> str | None:
    if not text:
        return None
    s = str(text).strip().upper()
    table = {"$": "USD", "US$": "USD", "USD": "USD", "US DOLLAR": "USD", "US DOLLARS": "USD",
             "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP", "C$": "CAD", "CAD": "CAD",
             "A$": "AUD", "AUD": "AUD", "₹": "INR", "INR": "INR"}
    if s in table:
        return table[s]
    for k, v in table.items():
        if len(k) == 3 and k in s:
            return v
    return s[:3] if re.fullmatch(r"[A-Z]{3}", s[:3]) else None


def first_line(text: str | None) -> str | None:
    if not text:
        return None
    for line in str(text).splitlines():
        if line.strip():
            return line.strip()
    return None


_SKU_IN_PARENS = re.compile(r"^(.*\S)\s*\(([A-Za-z0-9][A-Za-z0-9\-./]{1,24})\)\s*$")


def split_sku(description: str | None) -> tuple[str | None, str | None]:
    """'Corrugated box 18 in (CB-18)' -> ('Corrugated box 18 in', 'CB-18').
    A parenthesis is only taken as a SKU if it looks like a code (digit or hyphen, or upper-case
    inside a mixed-case description), so '(black)' stays part of the description."""
    if not description:
        return description, None
    m = _SKU_IN_PARENS.match(description.strip())
    if not m:
        return description, None
    desc, code = m[1], m[2]
    looks_like_code = any(c.isdigit() for c in code) or "-" in code or (
        code.isupper() and not desc.isupper())
    return (desc, code) if looks_like_code else (description, None)


_STOP = {"and", "of", "the", "a", "an", "for", "per", "with", "to", "in", "as", "order", "box"}


def tokens(text: str | None) -> set[str]:
    out = set()
    for w in re.split(r"[^a-z0-9]+", skeleton(text or "")):
        if not w or w in _STOP:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def description_similarity(a: str | None, b: str | None) -> float:
    """Token overlap, averaged both ways (0-1). 'Ergonomic mesh task chair (black)' vs
    'Ergonomic office chair, mesh' -> 0.68."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    return round(0.5 * inter / len(ta) + 0.5 * inter / len(tb), 3)
