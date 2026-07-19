from collections.abc import Sequence
from dataclasses import dataclass

from backend.app.engine.models.transaction import Transaction
from backend.app.engine.matcher.scorer import TransactionScorer


@dataclass
class AlignmentResult:
    ledger_index: int | None
    bank_index: int | None
    score: float
    variance: float
    reason: str = ""


class SequenceAligner:
    def align(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        scorer: TransactionScorer,
    ) -> list[AlignmentResult]:
        """
        Returns an ordered list of AlignmentResult.

        This will eventually implement dynamic programming
        to preserve transaction sequence while maximizing
        total reconciliation score.
        """
        _ = (ledger_transactions, bank_transactions, scorer)
        raise NotImplementedError(
            "Sequence alignment algorithm not implemented yet."
        )
