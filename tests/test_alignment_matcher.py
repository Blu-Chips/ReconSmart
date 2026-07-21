"""Tests for sequence-preserving variance-workpaper alignment."""

from datetime import date
from decimal import Decimal

from backend.app.engine.matcher.alignment_matcher import align_transactions
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.models.transaction import Transaction, TransactionSource
from backend.app.engine.run import MatchedPair


def _txn(row: int, day: int, amount: str, source: TransactionSource) -> Transaction:
    return Transaction(
        row_number=row,
        source=source,
        transaction_date=date(2026, 1, day),
        amount=Decimal(amount),
        currency="USD",
        reference=f"REF-{row}",
    )


def _pair(ledger: Transaction, bank: Transaction, status: str = "MATCHED") -> MatchedPair:
    return MatchedPair(
        ledger_transaction=ledger,
        bank_transaction=bank,
        result=MatchResult(ledger.row_number, bank.row_number, 100, status, Decimal("0")),
    )


def test_alignment_inserts_bank_blank_for_ledger_only_without_shifting_later_pair() -> None:
    ledger_one = _txn(1, 1, "100", TransactionSource.LEDGER)
    ledger_missing = _txn(2, 2, "150", TransactionSource.LEDGER)
    ledger_two = _txn(3, 3, "200", TransactionSource.LEDGER)
    bank_one = _txn(11, 1, "100", TransactionSource.BANK)
    bank_two = _txn(13, 3, "200", TransactionSource.BANK)

    rows = align_transactions(
        [ledger_one, ledger_missing, ledger_two],
        [bank_one, bank_two],
        [_pair(ledger_one, bank_one), _pair(ledger_two, bank_two)],
    )

    assert [
        (r.ledger.row_number if r.ledger else None, r.bank.row_number if r.bank else None)
        for r in rows
    ] == [(1, 11), (2, None), (3, 13)]
    assert rows[1].status == "LEDGER_ONLY"


def test_alignment_inserts_ledger_blank_for_bank_only_without_shifting_later_pair() -> None:
    ledger_one = _txn(1, 1, "100", TransactionSource.LEDGER)
    ledger_two = _txn(3, 3, "200", TransactionSource.LEDGER)
    bank_one = _txn(11, 1, "100", TransactionSource.BANK)
    bank_missing = _txn(12, 2, "150", TransactionSource.BANK)
    bank_two = _txn(13, 3, "200", TransactionSource.BANK)

    rows = align_transactions(
        [ledger_one, ledger_two],
        [bank_one, bank_missing, bank_two],
        [_pair(ledger_one, bank_one), _pair(ledger_two, bank_two)],
    )

    assert [
        (r.ledger.row_number if r.ledger else None, r.bank.row_number if r.bank else None)
        for r in rows
    ] == [(1, 11), (None, 12), (3, 13)]
    assert rows[1].status == "BANK_ONLY"
