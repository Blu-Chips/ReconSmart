"""Deterministic candidate generation with cross-field narrative evidence."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from backend.app.engine.config import ScoringWeights
from backend.app.engine.matcher.text_evidence import (
    classify_description_evidence,
    reference_in_bank_description,
)
from backend.app.engine.models.transaction import Transaction


@dataclass(frozen=True)
class Candidate:
    ledger_row_number: int
    bank_row_number: int
    amount: Decimal
    score: float
    date_delta_days: int
    reasons: tuple[str, ...]


class CandidateGenerator:
    def generate(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        max_date_delta_days: int = 2,
        weights: ScoringWeights | None = None,
    ) -> list[Candidate]:
        w = weights or ScoringWeights()
        candidates: list[Candidate] = []

        for ledger_transaction in ledger_transactions:
            for bank_transaction in bank_transactions:
                if ledger_transaction.amount != bank_transaction.amount:
                    continue

                date_delta_days = abs(
                    (ledger_transaction.transaction_date - bank_transaction.transaction_date).days
                )
                reference_match = (
                    ledger_transaction.normalized_reference is not None
                    and ledger_transaction.normalized_reference
                    == bank_transaction.normalized_reference
                )
                description_exact = (
                    ledger_transaction.normalized_description is not None
                    and ledger_transaction.normalized_description
                    == bank_transaction.normalized_description
                )
                ref_in_bank_desc = reference_in_bank_description(
                    ledger_transaction.normalized_reference or ledger_transaction.reference,
                    bank_transaction.normalized_description or bank_transaction.description,
                )
                # Document numbers (batch-entry-trans) often appear in bank narrations.
                if not ref_in_bank_desc and ledger_transaction.document_number:
                    ref_in_bank_desc = reference_in_bank_description(
                        ledger_transaction.document_number.replace("-", ""),
                        bank_transaction.normalized_description or bank_transaction.description,
                        min_length=6,
                    )

                desc_reason = None
                if not description_exact:
                    desc_reason = classify_description_evidence(
                        ledger_transaction.normalized_description
                        or ledger_transaction.description,
                        bank_transaction.normalized_description or bank_transaction.description,
                    )

                # Admit candidates when amount matches and any of: date window,
                # exact reference, or ledger ref/doc embedded in bank description.
                if (
                    not reference_match
                    and not ref_in_bank_desc
                    and date_delta_days > max_date_delta_days
                ):
                    continue

                reasons: list[str] = ["amount_exact"]
                score = w.amount_exact

                if reference_match:
                    reasons.append("reference_exact")
                    score += w.reference_exact
                elif ref_in_bank_desc:
                    reasons.append("ref_in_bank_description")
                    score += w.ref_in_bank_description

                if date_delta_days == 0:
                    reasons.append("date_exact")
                    score += w.date_exact
                elif date_delta_days <= max_date_delta_days:
                    reasons.append("date_window")
                    score += w.date_window

                if description_exact:
                    reasons.append("description_exact")
                    score += w.description_exact
                elif desc_reason == "description_strong":
                    reasons.append("description_strong")
                    score += w.description_partial
                elif desc_reason == "description_partial":
                    reasons.append("description_partial")
                    score += w.description_partial * 0.5

                candidates.append(
                    Candidate(
                        ledger_row_number=ledger_transaction.row_number,
                        bank_row_number=bank_transaction.row_number,
                        amount=ledger_transaction.amount,
                        score=score,
                        date_delta_days=date_delta_days,
                        reasons=tuple(reasons),
                    )
                )

        return candidates
