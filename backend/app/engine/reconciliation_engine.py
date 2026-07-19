from app.engine.matcher.scorer import TransactionScorer
from app.engine.sequence.sequence_aligner import SequenceAligner


class ReconciliationEngine:

    def __init__(self):

        self.scorer = TransactionScorer()
        self.aligner = SequenceAligner()

    def reconcile(
        self,
        ledger_transactions,
        bank_transactions,
    ):

        return self.aligner.align(
            ledger_transactions,
            bank_transactions,
            self.scorer,
        )