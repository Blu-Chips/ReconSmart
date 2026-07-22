from dataclasses import dataclass
from decimal import Decimal

from backend.app.engine.models.transaction import Transaction


@dataclass
class ScoreResult:
    score: float
    variance: Decimal
    reason: str


class TransactionScorer:
    def score(self, ledger: Transaction, bank: Transaction) -> ScoreResult:
        score = 0.0
        reasons: list[str] = []

        # Amount (highest priority)
        amount_variance = abs(ledger.amount - bank.amount)

        if amount_variance == 0:
            score += 60
            reasons.append("Amount")
        else:
            return ScoreResult(
                score=0,
                variance=amount_variance,
                reason="Amount mismatch",
            )

        # Reference
        if (
            ledger.normalized_reference
            and ledger.normalized_reference == bank.normalized_reference
        ) or (
            ledger.reference
            and ledger.reference == bank.reference
        ):
            score += 25
            reasons.append("Reference")

        # Date
        days = abs((ledger.transaction_date - bank.transaction_date).days)

        if days == 0:
            score += 15
            reasons.append("Date")

        elif days <= 2:
            score += 10
            reasons.append("Date±2")

        return ScoreResult(
            score=score,
            variance=amount_variance,
            reason=", ".join(reasons),
        )
