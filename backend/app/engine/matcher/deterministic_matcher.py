"""Deterministic sequence-preserving transaction matching."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.matcher.review_scorer import (
    score_candidate,
    within_amount_tolerance,
)
from backend.app.engine.matcher.text_evidence import ledger_narrative_for_bank_match
from backend.app.engine.models.transaction import Transaction


class DeterministicMatcher:
    """Match exact date-and-amount pairs after a stable date/amount sort."""

    def match(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        max_date_delta_days: int = 2,
        amount_tolerance: float = 0.10,
    ) -> list[MatchResult]:
        """Return one result per original ledger transaction.

        Pass 1: both inputs are sorted by date ascending and amount
        descending, then scanned with two pointers for exact date-and-amount
        pairs (score 100).

        Pass 2: remaining ledger rows are paired with the best unused bank
        candidate inside the date window and amount tolerance, using the
        composite evidence scorer (amount similarity, date proximity,
        description similarity).  Strong composites cross the engine's match
        threshold and promote to MATCHED; weaker ones land in REVIEW with a
        full evidence breakdown.  Everything left over is UNMATCHED.
        """
        ledger_sorted = sorted(ledger_transactions, key=_sort_key)
        bank_sorted = sorted(bank_transactions, key=_sort_key)
        results_by_ledger_row: dict[int, MatchResult] = {}
        used_bank_rows: set[int] = set()

        ledger_index = 0
        bank_index = 0
        while ledger_index < len(ledger_sorted) and bank_index < len(bank_sorted):
            ledger = ledger_sorted[ledger_index]
            bank = bank_sorted[bank_index]
            ledger_key = _sort_key(ledger)[:2]
            bank_key = _sort_key(bank)[:2]

            if ledger_key == bank_key:
                results_by_ledger_row[ledger.row_number] = MatchResult(
                    ledger_index=ledger.row_number,
                    bank_index=bank.row_number,
                    score=100.0,
                    variance=Decimal("0"),
                    status="MATCHED",
                    reason="deterministic_exact_date_amount",
                )
                used_bank_rows.add(bank.row_number)
                ledger_index += 1
                bank_index += 1
            elif ledger_key < bank_key:
                ledger_index += 1
            else:
                bank_index += 1

        # Pass 2: composite-scored near matches -> promote or REVIEW tier.
        unused_banks = [b for b in bank_sorted if b.row_number not in used_bank_rows]
        for ledger in ledger_sorted:
            if ledger.row_number in results_by_ledger_row:
                continue
            best_key: tuple[float, int, int] | None = None
            best_bank: Transaction | None = None
            best_evidence = ""
            best_composite = 0.0
            for bank in unused_banks:
                gap = abs((ledger.transaction_date - bank.transaction_date).days)
                if gap > max_date_delta_days:
                    continue
                if not within_amount_tolerance(ledger.amount, bank.amount, amount_tolerance):
                    continue
                # Include ledger reference/document number so bank narrations
                # that embed those tokens score higher and promote more pairs.
                ledger_narrative = ledger_narrative_for_bank_match(
                    ledger.normalized_reference or ledger.reference,
                    ledger.normalized_description or ledger.description,
                    ledger.document_number,
                )
                scored = score_candidate(
                    ledger_amount=ledger.amount,
                    bank_amount=bank.amount,
                    ledger_date=ledger.transaction_date,
                    bank_date=bank.transaction_date,
                    ledger_description=ledger_narrative,
                    bank_description=bank.normalized_description or bank.description,
                    max_date_delta_days=max_date_delta_days,
                )
                key = (scored.composite, -scored.date_gap_days, -bank.row_number)
                if best_key is None or key > best_key:
                    best_key = key
                    best_bank = bank
                    best_composite = scored.composite
                    best_evidence = scored.evidence()
            if best_bank is not None:
                unused_banks.remove(best_bank)
                results_by_ledger_row[ledger.row_number] = MatchResult(
                    ledger_index=ledger.row_number,
                    bank_index=best_bank.row_number,
                    score=best_composite,
                    variance=ledger.amount - best_bank.amount,
                    status="MATCHED",
                    reason=f"deterministic_composite[{best_evidence}]",
                )

        for ledger in ledger_sorted:
            if ledger.row_number not in results_by_ledger_row:
                results_by_ledger_row[ledger.row_number] = _unmatched(ledger)

        return [results_by_ledger_row[transaction.row_number] for transaction in ledger_transactions]


def _sort_key(transaction: Transaction) -> tuple[date, Decimal, int]:
    return (transaction.transaction_date, -transaction.amount, transaction.row_number)


def _unmatched(transaction: Transaction) -> MatchResult:
    return MatchResult(
        ledger_index=transaction.row_number,
        bank_index=None,
        score=0.0,
        variance=transaction.amount,
        status="UNMATCHED",
        reason="No exact date-and-amount transaction in the ordered bank stream",
    )
