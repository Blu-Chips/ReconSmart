"""Reconciliation engine — staged orchestrator.

Pipeline:
  1. Primary matcher (SCORING | DETERMINISTIC)
  2. Classify MATCHED / REVIEW / UNMATCHED
  3. Optional residual soft-match on leftovers (feature flag)
  4. Optional order-conflict score reduction on matched pairs (feature flag)
  5. Audit + immutable ReconciliationRun
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from loguru import logger

from backend.app.engine.audit.audit_logger import AuditLogger
from backend.app.engine.config import ReconciliationConfig
from backend.app.engine.importer.transaction_importer import ImportedWorkbook
from backend.app.engine.matcher.deterministic_matcher import DeterministicMatcher
from backend.app.engine.matcher.exact_matcher import ExactMatcher
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.matcher.order_conflict import apply_order_conflict_scores
from backend.app.engine.matcher.residual_matcher import ResidualMatcher
from backend.app.engine.models.transaction import Transaction
from backend.app.engine.run import MatchedPair, ReconciliationRun


class ReconciliationEngine:
    """Orchestrates a reconciliation run from import through to result."""

    def __init__(
        self,
        config: ReconciliationConfig | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.config = config or ReconciliationConfig()
        self.audit = audit_logger or AuditLogger()
        self._matcher = ExactMatcher()
        self._deterministic_matcher = DeterministicMatcher()
        self._residual_matcher = ResidualMatcher()

    def reconcile(
        self,
        ledger: ImportedWorkbook,
        bank: ImportedWorkbook,
    ) -> ReconciliationRun:
        """Execute full multi-stage reconciliation; return immutable result."""
        run_id = uuid.uuid4().hex
        started_at = datetime.now(timezone.utc)

        logger.info(
            "Reconciliation run started | run_id={} | ledger={} ({} txns) | bank={} ({} txns)",
            run_id,
            ledger.source_file.name,
            len(ledger.transactions),
            bank.source_file.name,
            len(bank.transactions),
        )

        self.audit.log_run_start(
            run_id=run_id,
            config_snapshot=self.config.to_audit_dict(),
            ledger_meta={
                "file": ledger.source_file.name,
                "profile": ledger.profile_name,
                "transaction_count": len(ledger.transactions),
            },
            bank_meta={
                "file": bank.source_file.name,
                "profile": bank.profile_name,
                "transaction_count": len(bank.transactions),
            },
        )

        # --- Stage 1: primary matcher ---
        if self.config.reconciliation_mode == "DETERMINISTIC":
            match_results = self._deterministic_matcher.match(
                ledger_transactions=ledger.transactions,
                bank_transactions=bank.transactions,
                max_date_delta_days=self.config.max_date_delta_days,
                amount_tolerance=self.config.review_amount_tolerance,
            )
        else:
            match_results = self._matcher.match(
                ledger_transactions=ledger.transactions,
                bank_transactions=bank.transactions,
                max_date_delta_days=self.config.max_date_delta_days,
                weights=self.config.scoring_weights,
            )

        # --- Stage 2: classify primary results ---
        matched_pairs: list[MatchedPair] = []
        review_pairs: list[MatchedPair] = []
        unmatched_ledger: list[Transaction] = []
        matched_bank_rows: set[int] = set()
        txn_by_row = _index_by_row(bank.transactions)
        ledger_by_row = _index_by_row(ledger.transactions)

        for result, ledger_txn in zip(match_results, ledger.transactions, strict=False):
            pair = _classify_pair(
                result=result,
                ledger_txn=ledger_txn,
                txn_by_row=txn_by_row,
                threshold=self.config.match_threshold,
            )
            if pair is None:
                unmatched_ledger.append(ledger_txn)
                self.audit.log_unmatch_ledger(
                    run_id=run_id,
                    ledger_row=ledger_txn.row_number,
                    reason=result.reason or "No candidate met matching criteria",
                    details={
                        "amount": str(ledger_txn.amount),
                        "date": ledger_txn.transaction_date.isoformat(),
                        "reference": ledger_txn.reference,
                    },
                )
                continue

            bank_txn, status, final_result = pair
            matched_bank_rows.add(bank_txn.row_number)
            if status == "MATCHED":
                matched_pairs.append(
                    MatchedPair(ledger_txn, bank_txn, final_result)
                )
            else:
                review_pairs.append(
                    MatchedPair(ledger_txn, bank_txn, final_result)
                )
            self.audit.log_match(
                run_id=run_id,
                ledger_row=ledger_txn.row_number,
                bank_row=bank_txn.row_number,
                score=final_result.score,
                status=status,
                reason=final_result.reason,
                details={
                    "ledger_amount": str(ledger_txn.amount),
                    "bank_amount": str(bank_txn.amount),
                    "ledger_ref": ledger_txn.reference,
                    "bank_ref": bank_txn.reference,
                    "ledger_date": ledger_txn.transaction_date.isoformat(),
                    "bank_date": bank_txn.transaction_date.isoformat(),
                    "stage": "primary",
                },
            )

        # --- Stage 3: residual soft-match (optional module) ---
        if self.config.features.enable_residual_soft_match:
            residual_ledger = list(unmatched_ledger)
            residual_bank = [
                txn for txn in bank.transactions if txn.row_number not in matched_bank_rows
            ]
            residual_results = self._residual_matcher.match(
                residual_ledger, residual_bank, self.config.residual
            )
            claimed_ledger_rows: set[int] = set()
            for result in residual_results:
                if result.bank_index is None or result.ledger_index is None:
                    continue
                ledger_row = int(result.ledger_index)  # type: ignore[arg-type]
                bank_row = int(result.bank_index)  # type: ignore[arg-type]
                if ledger_row in claimed_ledger_rows or bank_row in matched_bank_rows:
                    continue
                ledger_txn = ledger_by_row.get(ledger_row)
                bank_txn = txn_by_row.get(bank_row)
                if ledger_txn is None or bank_txn is None:
                    continue

                claimed_ledger_rows.add(ledger_row)
                matched_bank_rows.add(bank_row)
                status = (
                    "MATCHED"
                    if result.score >= self.config.match_threshold
                    else "REVIEW"
                )
                final = MatchResult(
                    ledger_index=result.ledger_index,
                    bank_index=result.bank_index,
                    score=result.score,
                    variance=result.variance,
                    status=status,
                    reason=result.reason,
                )
                if status == "MATCHED":
                    matched_pairs.append(MatchedPair(ledger_txn, bank_txn, final))
                else:
                    review_pairs.append(MatchedPair(ledger_txn, bank_txn, final))
                self.audit.log_match(
                    run_id=run_id,
                    ledger_row=ledger_row,
                    bank_row=bank_row,
                    score=final.score,
                    status=status,
                    reason=final.reason,
                    details={
                        "ledger_amount": str(ledger_txn.amount),
                        "bank_amount": str(bank_txn.amount),
                        "stage": "residual_soft",
                    },
                )

            unmatched_ledger = [
                txn for txn in unmatched_ledger if txn.row_number not in claimed_ledger_rows
            ]

        # --- Stage 4: order-conflict score reduction (optional module) ---
        if self.config.features.enable_order_conflict_match and matched_pairs:
            before = matched_pairs
            matched_pairs = apply_order_conflict_scores(
                matched_pairs, self.config.order_conflict
            )
            for old, new in zip(before, matched_pairs, strict=True):
                if old.result.score != new.result.score or old.result.reason != new.result.reason:
                    self.audit.log_match(
                        run_id=run_id,
                        ledger_row=new.ledger_transaction.row_number,
                        bank_row=new.bank_transaction.row_number,
                        score=new.result.score,
                        status=new.result.status,
                        reason=new.result.reason,
                        details={
                            "stage": "order_conflict_adjust",
                            "prior_score": old.result.score,
                        },
                    )
            # force_matched keeps them in matched; if not, re-bucket by threshold
            if not self.config.order_conflict.force_matched:
                kept: list[MatchedPair] = []
                for pair in matched_pairs:
                    if pair.result.score >= self.config.match_threshold:
                        kept.append(pair)
                    else:
                        review_pairs.append(
                            MatchedPair(
                                pair.ledger_transaction,
                                pair.bank_transaction,
                                MatchResult(
                                    ledger_index=pair.result.ledger_index,
                                    bank_index=pair.result.bank_index,
                                    score=pair.result.score,
                                    variance=pair.result.variance,
                                    status="REVIEW",
                                    reason=pair.result.reason,
                                ),
                            )
                        )
                matched_pairs = kept

        # --- Stage 5: unmatched bank ---
        unmatched_bank: list[Transaction] = [
            txn for txn in bank.transactions if txn.row_number not in matched_bank_rows
        ]
        for bank_txn in unmatched_bank:
            self.audit.log_unmatch_bank(
                run_id=run_id,
                bank_row=bank_txn.row_number,
                reason="No ledger candidate claimed this bank transaction",
                details={
                    "amount": str(bank_txn.amount),
                    "date": bank_txn.transaction_date.isoformat(),
                    "reference": bank_txn.reference,
                },
            )

        completed_at = datetime.now(timezone.utc)
        run = ReconciliationRun(
            run_id=run_id,
            started_at=started_at,
            completed_at=completed_at,
            config=self.config,
            ledger_file=ledger.source_file.name,
            bank_file=bank.source_file.name,
            ledger_profile=ledger.profile_name,
            bank_profile=bank.profile_name,
            matched=tuple(matched_pairs),
            review=tuple(review_pairs),
            unmatched_ledger=tuple(unmatched_ledger),
            unmatched_bank=tuple(unmatched_bank),
            total_ledger=len(ledger.transactions),
            total_bank=len(bank.transactions),
        )

        self.audit.log_run_complete(run_id=run_id, summary=run.summary_dict())

        logger.info(
            "Reconciliation complete | run_id={} | matched={} | review={} "
            "| unmatched_ledger={} | unmatched_bank={} | rate={}%",
            run_id,
            run.matched_count,
            run.review_count,
            run.unmatched_ledger_count,
            run.unmatched_bank_count,
            run.match_rate,
        )

        return run


def _classify_pair(
    result: MatchResult,
    ledger_txn: Transaction,
    txn_by_row: dict[int, Transaction],
    threshold: float,
) -> tuple[Transaction, str, MatchResult] | None:
    """Map a primary MatchResult to (bank_txn, status, result) or None."""
    if result.status != "MATCHED" or result.bank_index is None:
        return None
    bank_row = int(result.bank_index)  # type: ignore[arg-type]
    bank_txn = txn_by_row.get(bank_row)
    if bank_txn is None:
        logger.warning("Matched bank_row {} not found in bank index", bank_row)
        return None
    if result.score >= threshold:
        return bank_txn, "MATCHED", result
    review_result = MatchResult(
        ledger_index=result.ledger_index,
        bank_index=result.bank_index,
        score=result.score,
        variance=result.variance,
        status="REVIEW",
        reason=result.reason,
    )
    return bank_txn, "REVIEW", review_result


def _index_by_row(transactions: Sequence[Transaction]) -> dict[int, Transaction]:
    """Build a lookup from row_number → Transaction for O(1) access."""
    return {txn.row_number: txn for txn in transactions}
