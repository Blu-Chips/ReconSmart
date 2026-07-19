from dataclasses import dataclass
from math import fabs


@dataclass
class ScoreResult:
    score: float
    variance: float
    reason: str


class TransactionScorer:

    def score(self, ledger, bank):

        score = 0.0
        reasons = []

        # Amount (highest priority)
        amount_variance = abs(ledger.amount - bank.amount)

        if amount_variance == 0:
            score += 60
            reasons.append("Amount")
        else:
            return ScoreResult(
                score=0,
                variance=amount_variance,
                reason="Amount mismatch"
            )

        # Reference
        if ledger.reference and ledger.reference == bank.reference:
            score += 25
            reasons.append("Reference")

        # Date
        days = abs((ledger.date - bank.date).days)

        if days == 0:
            score += 15
            reasons.append("Date")

        elif days <= 2:
            score += 10
            reasons.append("Date±2")

        return ScoreResult(
            score=score,
            variance=amount_variance,
            reason=", ".join(reasons)
        )