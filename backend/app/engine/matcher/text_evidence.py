"""Cross-field narrative evidence between ledger and bank transactions.

Bank statements often bury the ledger reference or narrative fragments inside
the bank description / narration column.  These helpers detect that signal
deterministically so scorers can award explainable points without inventing
matches from weak noise.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from rapidfuzz import fuzz

# Ignore tiny tokens — short numeric stubs create false positives.
_MIN_REF_LEN = 4
_MIN_TOKEN_LEN = 3
_PARTIAL_DESC_THRESHOLD = 70.0
_STRONG_DESC_THRESHOLD = 85.0


def compact_alnum(value: str | None) -> str:
    """Uppercase alphanumeric-only form for containment checks."""
    if not value:
        return ""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def reference_in_bank_description(
    ledger_reference: str | None,
    bank_description: str | None,
    *,
    min_length: int = _MIN_REF_LEN,
) -> bool:
    """True when a ledger reference is embedded in the bank narration.

    Checks both compact containment (``ABC123`` in ``FT ABC123 PAY``) and
    whole-token equality after splitting the bank description.
    """
    ref = compact_alnum(ledger_reference)
    if len(ref) < min_length:
        return False

    bank_desc = (bank_description or "").upper().strip()
    if not bank_desc:
        return False

    compact_desc = compact_alnum(bank_desc)
    if ref in compact_desc:
        return True

    for token in re.split(r"[^A-Z0-9]+", bank_desc):
        if not token:
            continue
        if token == ref or (len(token) >= min_length and (ref in token or token in ref)):
            return True
    return False


def description_overlap_score(
    ledger_description: str | None,
    bank_description: str | None,
) -> float:
    """Token-set similarity 0–100 between ledger and bank narratives."""
    left = (ledger_description or "").strip()
    right = (bank_description or "").strip()
    if not left or not right:
        return 0.0
    return float(fuzz.token_set_ratio(left, right))


def meaningful_tokens(*texts: str | None, min_length: int = _MIN_TOKEN_LEN) -> frozenset[str]:
    """Extract significant uppercase alphanumeric tokens from free text."""
    tokens: set[str] = set()
    for text in texts:
        if not text:
            continue
        for tok in re.split(r"[^A-Z0-9]+", str(text).upper()):
            if len(tok) >= min_length:
                tokens.add(tok)
    return frozenset(tokens)


def shared_token_count(
    ledger_texts: Sequence[str | None] | str | None,
    bank_texts: Sequence[str | None] | str | None,
    *,
    min_length: int = _MIN_TOKEN_LEN,
) -> int:
    """Count meaningful tokens shared between ledger-side and bank-side text."""
    if isinstance(ledger_texts, (str, type(None))):
        left = meaningful_tokens(ledger_texts, min_length=min_length)
    else:
        left = meaningful_tokens(*ledger_texts, min_length=min_length)
    if isinstance(bank_texts, (str, type(None))):
        right = meaningful_tokens(bank_texts, min_length=min_length)
    else:
        right = meaningful_tokens(*bank_texts, min_length=min_length)
    if not left or not right:
        return 0
    return len(left & right)


def significant_token_overlap(
    ledger_description: str | None,
    bank_description: str | None,
) -> bool:
    """True when at least one meaningful token is shared (length ≥ 3)."""
    return shared_token_count(ledger_description, bank_description) >= 1


def ledger_narrative_for_bank_match(
    reference: str | None,
    description: str | None,
    document_number: str | None = None,
) -> str:
    """Compose ledger-side text used when comparing against bank description."""
    parts = [p for p in (reference, document_number, description) if p and str(p).strip()]
    return " ".join(parts)


def classify_description_evidence(
    ledger_description: str | None,
    bank_description: str | None,
) -> str | None:
    """Return reason code for description evidence, or None if weak."""
    score = description_overlap_score(ledger_description, bank_description)
    if score >= _STRONG_DESC_THRESHOLD:
        return "description_strong"
    if score >= _PARTIAL_DESC_THRESHOLD or significant_token_overlap(
        ledger_description, bank_description
    ):
        return "description_partial"
    return None
