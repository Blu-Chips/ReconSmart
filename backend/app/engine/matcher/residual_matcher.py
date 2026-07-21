"""Soft residual matching for leftover ledger/bank transactions.

Runs **after** primary analysis.  Pairs only when all gates pass:

* absolute amount variance ≤ configured max (default 5.00)
* calendar date gap ≤ configured max (default 7 days)
* ≥ N shared meaningful words across reference/description fields

Deterministic greedy assignment (score ↓, date gap ↑, amount var ↑, row ↑).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from backend.app.engine.config import ResidualMatchPolicy
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.matcher.text_evidence import (
    ledger_narrative_for_bank_match,
    shared_token_count,
)
from backend.app.engine.models.transaction import Transaction


@dataclass(frozen=True)
class ResidualCandidate:
    ledger_row: int
    bank_row: int
    score: float
    variance: Decimal
    date_gap_days: int
    shared_tokens: int
    reason: str


class ResidualMatcher:
    """Optional post-pass: soft links among unmatched residuals."""

    def match(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        policy: ResidualMatchPolicy | None = None,
    ) -> list[MatchResult]:
        """Return residual matches only (not one-per-ledger)."""
        policy = policy or ResidualMatchPolicy()
        candidates = self._generate(ledger_transactions, bank_transactions, policy)
        return self._assign(candidates)

    def _generate(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        policy: ResidualMatchPolicy,
    ) -> list[ResidualCandidate]:
        candidates: list[ResidualCandidate] = []
        for ledger in ledger_transactions:
            ledger_text = ledger_narrative_for_bank_match(
                ledger.normalized_reference or ledger.reference,
                ledger.normalized_description or ledger.description,
                ledger.document_number,
            )
            for bank in bank_transactions:
                variance = ledger.amount - bank.amount
                if abs(variance) > policy.max_amount_variance:
                    continue
                date_gap = abs((ledger.transaction_date - bank.transaction_date).days)
                if date_gap > policy.max_date_delta_days:
                    continue
                bank_text = " ".join(
                    p
                    for p in (
                        bank.normalized_reference or bank.reference,
                        bank.normalized_description or bank.description,
                    )
                    if p
                )
                shared = shared_token_count(ledger_text, bank_text)
                if shared < policy.min_shared_tokens:
                    continue
                score = _residual_score(policy, shared, date_gap, abs(variance))
                candidates.append(
                    ResidualCandidate(
                        ledger_row=ledger.row_number,
                        bank_row=bank.row_number,
                        score=score,
                        variance=variance,
                        date_gap_days=date_gap,
                        shared_tokens=shared,
                        reason=(
                            f"residual_soft[tokens={shared}, "
                            f"date_gap={date_gap}d, "
                            f"amount_var={variance}]"
                        ),
                    )
                )
        return candidates

    def _assign(self, candidates: Sequence[ResidualCandidate]) -> list[MatchResult]:
        chosen: list[MatchResult] = []
        used_ledger: set[int] = set()
        used_bank: set[int] = set()
        for candidate in sorted(
            candidates,
            key=lambda c: (
                -c.score,
                c.date_gap_days,
                abs(c.variance),
                c.ledger_row,
                c.bank_row,
            ),
        ):
            if candidate.ledger_row in used_ledger or candidate.bank_row in used_bank:
                continue
            used_ledger.add(candidate.ledger_row)
            used_bank.add(candidate.bank_row)
            chosen.append(
                MatchResult(
                    ledger_index=candidate.ledger_row,
                    bank_index=candidate.bank_row,
                    score=candidate.score,
                    variance=candidate.variance,
                    status="MATCHED",
                    reason=candidate.reason,
                )
            )
        return chosen


def _residual_score(
    policy: ResidualMatchPolicy,
    shared_tokens: int,
    date_gap_days: int,
    amount_variance: Decimal,
) -> float:
    """Explainable score: base + token/date/amount closeness bonuses."""
    days_close = max(0, policy.max_date_delta_days - date_gap_days)
    amount_close = max(
        0.0, float(policy.max_amount_variance) - float(amount_variance)
    )
    score = (
        policy.base_score
        + shared_tokens * policy.token_bonus
        + days_close * policy.date_bonus_per_day_close
        + amount_close * policy.amount_bonus_per_unit_close
    )
    return round(score, 1)
