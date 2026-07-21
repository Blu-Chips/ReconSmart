"""Sequence-preserving alignment for a reconciliation variance workpaper.

Confirmed pairs are anchors.  Order-conflict (crossing) pairs are still drawn
as matched side-by-side rows with status ``ORDER_CONFLICT`` rather than being
split into one-sided gaps — they are real matches at lower confidence.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from typing import Literal

from backend.app.engine.models.transaction import Transaction
from backend.app.engine.run import MatchedPair

AlignmentStatus = Literal["MATCHED", "REVIEW", "LEDGER_ONLY", "BANK_ONLY", "ORDER_CONFLICT"]


@dataclass(frozen=True)
class AlignedRow:
    """One visual row in the side-by-side variance analysis."""

    ledger: Transaction | None
    bank: Transaction | None
    status: AlignmentStatus
    variance: Decimal | None
    action: str


def transaction_sort_key(transaction: Transaction) -> tuple[date, Decimal, time, int]:
    """Return the business sort key: date, amount, usable source time, row."""
    return (
        transaction.transaction_date,
        transaction.amount,
        _extract_time(transaction),
        transaction.row_number,
    )


def align_transactions(
    ledger_transactions: Sequence[Transaction],
    bank_transactions: Sequence[Transaction],
    matched_pairs: Iterable[MatchedPair] = (),
    review_pairs: Iterable[MatchedPair] = (),
) -> list[AlignedRow]:
    """Align two sorted streams; keep order-conflict pairs as matched rows."""
    ledger = sorted(ledger_transactions, key=transaction_sort_key)
    bank = sorted(bank_transactions, key=transaction_sort_key)
    bank_by_row = {transaction.row_number: transaction for transaction in bank}
    ledger_by_row = {transaction.row_number: transaction for transaction in ledger}
    bank_positions = {transaction.row_number: index for index, transaction in enumerate(bank)}
    ledger_positions = {transaction.row_number: index for index, transaction in enumerate(ledger)}

    pair_by_ledger: dict[int, tuple[int, str]] = {}
    pair_by_bank: dict[int, tuple[int, str]] = {}
    for pair, status in [
        *((pair, "MATCHED") for pair in matched_pairs),
        *((pair, "REVIEW") for pair in review_pairs),
    ]:
        # Prefer explicit order_conflict tag when present on the match result.
        effective = status
        if "order_conflict" in (pair.result.reason or ""):
            effective = "ORDER_CONFLICT"
        ledger_row = pair.ledger_transaction.row_number
        bank_row = pair.bank_transaction.row_number
        if ledger_row in ledger_positions and bank_row in bank_positions:
            pair_by_ledger[ledger_row] = (bank_row, effective)
            pair_by_bank[bank_row] = (ledger_row, effective)

    rows: list[AlignedRow] = []
    ledger_index = 0
    bank_index = 0
    emitted_ledger: set[int] = set()
    emitted_bank: set[int] = set()

    while ledger_index < len(ledger) or bank_index < len(bank):
        # Skip already-emitted items (emitted early due to order-conflict pairing).
        while ledger_index < len(ledger) and ledger[ledger_index].row_number in emitted_ledger:
            ledger_index += 1
        while bank_index < len(bank) and bank[bank_index].row_number in emitted_bank:
            bank_index += 1

        ledger_txn = ledger[ledger_index] if ledger_index < len(ledger) else None
        bank_txn = bank[bank_index] if bank_index < len(bank) else None

        if ledger_txn is None and bank_txn is None:
            break
        if ledger_txn is None:
            rows.append(_bank_only(bank_txn))
            emitted_bank.add(bank_txn.row_number)  # type: ignore[union-attr]
            bank_index += 1
            continue
        if bank_txn is None:
            rows.append(_ledger_only(ledger_txn))
            emitted_ledger.add(ledger_txn.row_number)
            ledger_index += 1
            continue

        ledger_pair = pair_by_ledger.get(ledger_txn.row_number)
        bank_pair = pair_by_bank.get(bank_txn.row_number)

        # Perfect anchor: both sides currently point at each other.
        if ledger_pair and ledger_pair[0] == bank_txn.row_number:
            status = ledger_pair[1]
            rows.append(_paired_row(ledger_txn, bank_txn, status))
            emitted_ledger.add(ledger_txn.row_number)
            emitted_bank.add(bank_txn.row_number)
            ledger_index += 1
            bank_index += 1
            continue

        # Crossing anchors: still emit the ledger's true bank partner as a match
        # (ORDER_CONFLICT) so the pair is not lost as a one-sided gap.
        if ledger_pair and bank_pair and ledger_pair[0] != bank_txn.row_number:
            partner_bank_row, status = ledger_pair
            if partner_bank_row not in emitted_bank and partner_bank_row in bank_by_row:
                partner_bank = bank_by_row[partner_bank_row]
                rows.append(
                    _paired_row(
                        ledger_txn,
                        partner_bank,
                        "ORDER_CONFLICT" if status == "MATCHED" else status,
                    )
                )
                emitted_ledger.add(ledger_txn.row_number)
                emitted_bank.add(partner_bank_row)
                ledger_index += 1
                continue
            # Partner already drawn; emit bank side of the cross next if needed.
            partner_ledger_row, b_status = bank_pair
            if partner_ledger_row not in emitted_ledger and partner_ledger_row in ledger_by_row:
                partner_ledger = ledger_by_row[partner_ledger_row]
                rows.append(
                    _paired_row(
                        partner_ledger,
                        bank_txn,
                        "ORDER_CONFLICT" if b_status == "MATCHED" else b_status,
                    )
                )
                emitted_ledger.add(partner_ledger_row)
                emitted_bank.add(bank_txn.row_number)
                bank_index += 1
                continue

        if ledger_pair and not bank_pair:
            rows.append(_bank_only(bank_txn))
            emitted_bank.add(bank_txn.row_number)
            bank_index += 1
            continue
        if bank_pair and not ledger_pair:
            rows.append(_ledger_only(ledger_txn))
            emitted_ledger.add(ledger_txn.row_number)
            ledger_index += 1
            continue

        if transaction_sort_key(ledger_txn) <= transaction_sort_key(bank_txn):
            rows.append(_ledger_only(ledger_txn))
            emitted_ledger.add(ledger_txn.row_number)
            ledger_index += 1
        else:
            rows.append(_bank_only(bank_txn))
            emitted_bank.add(bank_txn.row_number)
            bank_index += 1

    return rows


def _paired_row(ledger: Transaction, bank: Transaction, status: str) -> AlignedRow:
    if status == "ORDER_CONFLICT":
        action = "Matched (order conflict — lower confidence)"
        aligned_status: AlignmentStatus = "ORDER_CONFLICT"
    elif status == "REVIEW":
        action = "Review date/reference"
        aligned_status = "REVIEW"
    else:
        action = "No action"
        aligned_status = "MATCHED"
    return AlignedRow(
        ledger=ledger,
        bank=bank,
        status=aligned_status,
        variance=ledger.amount - bank.amount,
        action=action,
    )


def _ledger_only(
    transaction: Transaction | None,
    status: AlignmentStatus = "LEDGER_ONLY",
    action: str = "Investigate: missing from bank",
) -> AlignedRow:
    assert transaction is not None
    return AlignedRow(transaction, None, status, transaction.amount, action)


def _bank_only(
    transaction: Transaction | None,
    status: AlignmentStatus = "BANK_ONLY",
    action: str = "Investigate: missing from ledger",
) -> AlignedRow:
    assert transaction is not None
    return AlignedRow(None, transaction, status, -transaction.amount, action)


def _extract_time(transaction: Transaction) -> time:
    """Parse a source time conservatively; absent/unparseable values sort last."""
    for key, value in transaction.original_data.items():
        if "time" not in str(key).lower() or value in (None, ""):
            continue
        if isinstance(value, time):
            return value
        if isinstance(value, str):
            text = value.strip()
            for pattern in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p"):
                try:
                    from datetime import datetime

                    return datetime.strptime(text, pattern).time()
                except ValueError:
                    pass
    return time.max
