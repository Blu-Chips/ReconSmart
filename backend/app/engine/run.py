"""Result container for a completed reconciliation run.

``ReconciliationRun`` is the single output of
``ReconciliationEngine.reconcile()``.  It holds matched pairs, unmatched
items from both sides, summary statistics, and a reference to the full
audit trail.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from backend.app.engine.config import ReconciliationConfig
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.models.transaction import Transaction


@dataclass(frozen=True)
class MatchedPair:
    """A confirmed or review-flagged pair of transactions.

    Attributes:
        ledger_transaction: The ledger-side transaction.
        bank_transaction: The bank-side transaction.
        result: The match result with score, status, and reason.
    """

    ledger_transaction: Transaction
    bank_transaction: Transaction
    result: MatchResult


@dataclass(frozen=True)
class ReconciliationRun:
    """Immutable snapshot of a completed reconciliation run.

    Attributes:
        run_id: Unique identifier for this run (UUID4 string).
        started_at: UTC timestamp when the run began.
        completed_at: UTC timestamp when the run finished.
        config: The configuration used for this run.
        ledger_file: Name of the ledger source file.
        bank_file: Name of the bank source file.
        ledger_profile: Name of the import profile used for ledger data.
        bank_profile: Name of the import profile used for bank data.
        matched: Pairs classified as MATCHED (score >= threshold).
        review: Pairs classified as REVIEW (score < threshold).
        unmatched_ledger: Ledger transactions with no candidate.
        unmatched_bank: Bank transactions not claimed by any match.
        total_ledger: Total ledger transaction count.
        total_bank: Total bank transaction count.
    """

    run_id: str
    started_at: datetime
    completed_at: datetime
    config: ReconciliationConfig
    ledger_file: str
    bank_file: str
    ledger_profile: str
    bank_profile: str
    matched: tuple[MatchedPair, ...] = field(default_factory=tuple)
    review: tuple[MatchedPair, ...] = field(default_factory=tuple)
    unmatched_ledger: tuple[Transaction, ...] = field(default_factory=tuple)
    unmatched_bank: tuple[Transaction, ...] = field(default_factory=tuple)
    total_ledger: int = 0
    total_bank: int = 0

    @property
    def matched_count(self) -> int:
        """Number of confirmed matches."""
        return len(self.matched)

    @property
    def review_count(self) -> int:
        """Number of pairs flagged for review."""
        return len(self.review)

    @property
    def unmatched_ledger_count(self) -> int:
        """Number of unmatched ledger transactions."""
        return len(self.unmatched_ledger)

    @property
    def unmatched_bank_count(self) -> int:
        """Number of unmatched bank transactions."""
        return len(self.unmatched_bank)

    @property
    def match_rate(self) -> float:
        """Percentage of ledger transactions that matched (0.0–100.0)."""
        if self.total_ledger == 0:
            return 0.0
        return round(self.matched_count / self.total_ledger * 100, 2)

    @property
    def total_matched_amount(self) -> Decimal:
        """Sum of amounts across all confirmed matches."""
        return sum(
            (pair.ledger_transaction.amount for pair in self.matched),
            Decimal("0"),
        )

    @property
    def total_unmatched_ledger_amount(self) -> Decimal:
        """Sum of amounts across unmatched ledger transactions."""
        return sum(
            (txn.amount for txn in self.unmatched_ledger),
            Decimal("0"),
        )

    @property
    def total_unmatched_bank_amount(self) -> Decimal:
        """Sum of amounts across unmatched bank transactions."""
        return sum(
            (txn.amount for txn in self.unmatched_bank),
            Decimal("0"),
        )

    @property
    def total_review_amount(self) -> Decimal:
        """Sum of amounts across review-flagged pairs."""
        return sum(
            (pair.ledger_transaction.amount for pair in self.review),
            Decimal("0"),
        )

    def summary_dict(self) -> dict[str, object]:
        """Plain-dict summary for audit logging and reporting."""
        return {
            "run_id": self.run_id,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat(),
            "total_ledger": self.total_ledger,
            "total_bank": self.total_bank,
            "matched_count": self.matched_count,
            "review_count": self.review_count,
            "unmatched_ledger_count": self.unmatched_ledger_count,
            "unmatched_bank_count": self.unmatched_bank_count,
            "match_rate": self.match_rate,
            "total_matched_amount": str(self.total_matched_amount),
            "total_unmatched_ledger_amount": str(self.total_unmatched_ledger_amount),
            "total_unmatched_bank_amount": str(self.total_unmatched_bank_amount),
            "total_review_amount": str(self.total_review_amount),
        }
