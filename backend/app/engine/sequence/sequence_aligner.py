from dataclasses import dataclass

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
        ledger_transactions,
        bank_transactions,
        scorer,
    ):
        """
        Returns an ordered list of AlignmentResult.

        This will eventually implement dynamic programming
        to preserve transaction sequence while maximizing
        total reconciliation score.
        """
        raise NotImplementedError(
            "Sequence alignment algorithm not implemented yet."
        )