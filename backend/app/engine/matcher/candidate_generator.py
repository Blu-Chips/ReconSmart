from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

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
    ) -> list[Candidate]:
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
                description_match = (
                    ledger_transaction.normalized_description is not None
                    and ledger_transaction.normalized_description
                    == bank_transaction.normalized_description
                )

                if not reference_match and date_delta_days > max_date_delta_days:
                    continue

                reasons: list[str] = ["amount_exact"]
                score = 60.0

                if reference_match:
                    reasons.append("reference_exact")
                    score += 25.0

                if date_delta_days == 0:
                    reasons.append("date_exact")
                    score += 15.0
                elif date_delta_days <= max_date_delta_days:
                    reasons.append("date_window")
                    score += 10.0

                if description_match:
                    reasons.append("description_exact")
                    score += 5.0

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
