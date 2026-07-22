"""Composite evidence scorer for near-match review candidates.

Goes beyond the pass/fail tolerance rules used by market tools (Trintech,
BlackLine): every near-match candidate receives a transparent 0-100
composite built from three independent evidence factors, each of which is
also reported individually so reviewers can see *why* a pair scores as it
does.

Factors:
    amount_similarity: Relative-difference score with a classic accounting
        digit-transposition boost (differences divisible by 9 with equal
        digit multisets are typical keying transpositions).
    date_proximity: Linear decay across the configured date window.
    description_similarity: RapidFuzz token-set ratio over normalized
        descriptions, catching reordered/partial narrative overlap.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from rapidfuzz import fuzz

# Factor weights — amount evidence dominates, as in professional practice.
WEIGHT_AMOUNT = 0.50
WEIGHT_DATE = 0.25
WEIGHT_DESCRIPTION = 0.25

# A digit-transposition keying error always differs by a multiple of 9.
_TRANSPOSITION_DIVISOR = Decimal("9")
_TRANSPOSITION_BOOST = 90.0


@dataclass(frozen=True)
class CompositeScore:
    """Composite 0-100 score plus the per-factor evidence behind it."""

    composite: float
    amount_similarity: float
    date_gap_days: int
    date_proximity: float
    description_similarity: float
    is_digit_transposition: bool

    def evidence(self) -> str:
        """Human-readable factor breakdown for reports and audit reasons."""
        parts = [
            f"amount_sim={self.amount_similarity:.0f}",
            f"date_gap={self.date_gap_days}d",
            f"desc_sim={self.description_similarity:.0f}",
        ]
        if self.is_digit_transposition:
            parts.append("digit_transposition")
        return ", ".join(parts)


def score_candidate(
    ledger_amount: Decimal,
    bank_amount: Decimal,
    ledger_date: date,
    bank_date: date,
    ledger_description: str | None,
    bank_description: str | None,
    max_date_delta_days: int,
) -> CompositeScore:
    """Score one ledger/bank near-match candidate on all three factors."""
    amount_sim, transposed = amount_similarity(ledger_amount, bank_amount)
    gap = abs((ledger_date - bank_date).days)
    date_prox = date_proximity(gap, max_date_delta_days)
    desc_sim = description_similarity(ledger_description, bank_description)
    composite = (
        WEIGHT_AMOUNT * amount_sim
        + WEIGHT_DATE * date_prox
        + WEIGHT_DESCRIPTION * desc_sim
    )
    return CompositeScore(
        composite=round(composite, 1),
        amount_similarity=round(amount_sim, 1),
        date_gap_days=gap,
        date_proximity=round(date_prox, 1),
        description_similarity=round(desc_sim, 1),
        is_digit_transposition=transposed,
    )


def amount_similarity(
    ledger_amount: Decimal, bank_amount: Decimal, tolerance_fraction: float = 0.10
) -> tuple[float, bool]:
    """Score amount closeness 0-100; detect digit transpositions.

    Returns (score, is_transposition).  Equal amounts score 100.  Within the
    tolerance fraction the score decays linearly; outside it the score is 0
    unless the difference looks like a digit-transposition keying error.
    """
    if ledger_amount == bank_amount:
        return 100.0, False
    largest = max(abs(ledger_amount), abs(bank_amount))
    if largest == 0:
        return 0.0, False
    relative_diff = abs(ledger_amount - bank_amount) / largest
    transposed = _is_digit_transposition(ledger_amount, bank_amount)
    if relative_diff <= tolerance_fraction:
        score = 100.0 * (1.0 - float(relative_diff) / tolerance_fraction)
        return (max(score, _TRANSPOSITION_BOOST) if transposed else score), transposed
    if transposed:
        return _TRANSPOSITION_BOOST, True
    return 0.0, False


def date_proximity(gap_days: int, max_date_delta_days: int) -> float:
    """Linear decay from 100 (same day) to 0 at the edge of the window."""
    if gap_days > max_date_delta_days:
        return 0.0
    return 100.0 * (1.0 - gap_days / (max_date_delta_days + 1))


def description_similarity(
    ledger_description: str | None, bank_description: str | None
) -> float:
    """Token-set fuzzy similarity; missing narratives score 0."""
    if not ledger_description or not bank_description:
        return 0.0
    return float(fuzz.token_set_ratio(ledger_description, bank_description))


def within_amount_tolerance(
    ledger_amount: Decimal, bank_amount: Decimal, tolerance_fraction: float
) -> bool:
    """True when amounts are close enough to consider pairing at all."""
    if ledger_amount == bank_amount:
        return True
    largest = max(abs(ledger_amount), abs(bank_amount))
    if largest == 0:
        return False
    if abs(ledger_amount - bank_amount) / largest <= tolerance_fraction:
        return True
    return _is_digit_transposition(ledger_amount, bank_amount)


def _is_digit_transposition(a: Decimal, b: Decimal) -> bool:
    """Classic keying transposition: difference divisible by 9, same digits."""
    difference = abs(a - b)
    if difference == 0 or difference % _TRANSPOSITION_DIVISOR != 0:
        return False
    return _digit_multiset(a) == _digit_multiset(b)


def _digit_multiset(amount: Decimal) -> str:
    digits = [ch for ch in f"{abs(amount):f}" if ch.isdigit()]
    stripped = "".join(digits).lstrip("0").rstrip("0")
    return "".join(sorted(stripped))
