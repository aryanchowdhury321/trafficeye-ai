"""Licence plate text normalization, Indian format validation, and confusion correction."""

import re
from dataclasses import dataclass

INDIAN_STANDARD_REGEX = re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{0,3}[0-9]{4}$")
INDIAN_BH_REGEX = re.compile(r"^[0-9]{2}BH[0-9]{4}[A-Z]{1,2}$")

INDIAN_STATE_CODES: frozenset[str] = frozenset(
    {
        "AN",
        "AP",
        "AR",
        "AS",
        "BR",
        "CG",
        "CH",
        "DD",
        "DL",
        "DN",
        "GA",
        "GJ",
        "HP",
        "HR",
        "JH",
        "JK",
        "KA",
        "KL",
        "LA",
        "LD",
        "MH",
        "ML",
        "MN",
        "MP",
        "MZ",
        "NL",
        "OD",
        "OR",
        "PB",
        "PY",
        "RJ",
        "SK",
        "TN",
        "TR",
        "TS",
        "UA",
        "UK",
        "UP",
        "WB",
    }
)

TO_DIGIT_MAP: dict[str, str] = {
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "Z": "2",
    "S": "5",
    "G": "6",
    "B": "8",
}

TO_LETTER_MAP: dict[str, str] = {
    "0": "O",
    "1": "I",
    "2": "Z",
    "5": "S",
    "6": "G",
    "8": "B",
}


@dataclass(slots=True)
class PlateMatchResult:
    """Normalized plate text and validity metadata."""

    normalized: str
    is_valid_format: bool
    state_valid: bool
    format_type: str  # "IN_STANDARD", "IN_BH", "CUSTOM", or "INVALID"


def clean_plate_chars(raw_text: str) -> str:
    """Uppercase and strip all non-alphanumeric characters."""
    return re.sub(r"[^A-Z0-9]", "", raw_text.upper())


def _to_digits(chars: str) -> str:
    return "".join(TO_DIGIT_MAP.get(c, c) for c in chars)


def _to_letters(chars: str) -> str:
    return "".join(TO_LETTER_MAP.get(c, c) for c in chars)


def _try_bh_series(cleaned: str) -> str | None:
    # Expected length 9 or 10: YY BH NNNN X[X]
    if len(cleaned) not in {9, 10}:
        return None
    yy = _to_digits(cleaned[:2])
    bh = _to_letters(cleaned[2:4])
    nums = _to_digits(cleaned[4:8])
    tail = _to_letters(cleaned[8:])
    candidate = f"{yy}{bh}{nums}{tail}"
    if INDIAN_BH_REGEX.match(candidate):
        return candidate
    return None


def _try_standard_indian(cleaned: str) -> str | None:
    # Standard lengths: 7 to 11 chars: SS D[D] [LLL] NNNN
    if not (7 <= len(cleaned) <= 11):
        return None

    state = _to_letters(cleaned[:2])
    tail_digits = _to_digits(cleaned[-4:])
    middle = cleaned[2:-4]
    if not state.isalpha() or not tail_digits.isdigit() or len(middle) < 1:
        return None

    # Try RTO code length 2 first, then 1
    for rto_len in (2, 1):
        if len(middle) < rto_len:
            continue
        rto = _to_digits(middle[:rto_len])
        series = _to_letters(middle[rto_len:])
        if not rto.isdigit():
            continue
        if series and not series.isalpha():
            continue
        candidate = f"{state}{rto}{series}{tail_digits}"
        if INDIAN_STANDARD_REGEX.match(candidate):
            return candidate
    return None


def postprocess_plate(
    raw_text: str,
    *,
    country: str = "IN",
    custom_regex: str | None = None,
) -> PlateMatchResult:
    """Normalize OCR output and fix positional character confusions."""
    cleaned = clean_plate_chars(raw_text)
    if not cleaned:
        return PlateMatchResult("", False, False, "INVALID")

    if custom_regex:
        pat = re.compile(custom_regex)
        matched = bool(pat.match(cleaned))
        return PlateMatchResult(cleaned, matched, matched, "CUSTOM" if matched else "INVALID")

    if country.upper() != "IN":
        valid = len(cleaned) >= 4
        return PlateMatchResult(cleaned, valid, valid, "CUSTOM" if valid else "INVALID")

    # Check BH series first if 3rd-4th chars resemble BH (e.g. 22BH1234AA or 228H1234AA)
    bh_cand = _try_bh_series(cleaned)
    if bh_cand is not None:
        return PlateMatchResult(bh_cand, True, True, "IN_BH")

    std_cand = _try_standard_indian(cleaned)
    if std_cand is not None:
        state_ok = std_cand[:2] in INDIAN_STATE_CODES
        return PlateMatchResult(std_cand, True, state_ok, "IN_STANDARD")

    return PlateMatchResult(cleaned, False, False, "INVALID")
