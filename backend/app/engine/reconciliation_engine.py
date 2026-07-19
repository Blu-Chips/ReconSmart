from collections.abc import Sequence

from backend.app.engine.matcher.scorer import TransactionScorer
from backend.app.engine.models.transaction import Transaction
from backend.app.engine.sequence.sequence_aligner import AlignmentResult, SequenceAligner


class ReconciliationEngine:
    def __init__(self) -> None:
        self.scorer = TransactionScorer()
        self.aligner = SequenceAligner()

    def reconcile(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
    ) -> list[AlignmentResult]:
        return self.aligner.align(
            ledger_transactions,
            bank_transactions,
            self.scorer,
        )
