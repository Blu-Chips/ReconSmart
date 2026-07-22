"""Tests for the unified ReconciliationEngine.

Validates the full pipeline: import → reconcile → verify results,
including match/review/unmatched classification and determinism.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

from backend.app.engine.audit.audit_logger import AuditLogger
from backend.app.engine.config import ReconciliationConfig
from backend.app.engine.importer.transaction_importer import TransactionImporter
from backend.app.engine.models.transaction import Transaction, TransactionSource
from backend.app.engine.reconciliation_engine import ReconciliationEngine
from backend.app.engine.importer.transaction_importer import ImportedWorkbook


ROOT = Path(__file__).resolve().parents[1]


def _make_workbook(
    transactions: list[Transaction],
    source: TransactionSource = TransactionSource.LEDGER,
    profile_name: str = "test",
    file_name: str = "test.xlsx",
) -> ImportedWorkbook:
    """Build a minimal ImportedWorkbook for testing."""
    return ImportedWorkbook(
        profile_name=profile_name,
        source=source,
        source_file=Path(file_name),
        worksheet_name="Sheet1",
        row_count=len(transactions),
        column_count=10,
        transactions=transactions,
    )


def _txn(
    row: int,
    dt: date,
    amount: str,
    source: TransactionSource = TransactionSource.LEDGER,
    reference: str | None = None,
    normalized_reference: str | None = None,
) -> Transaction:
    return Transaction(
        row_number=row,
        source=source,
        transaction_date=dt,
        amount=Decimal(amount),
        currency="USD",
        reference=reference,
        normalized_reference=normalized_reference,
    )


def test_engine_matches_identical_transactions() -> None:
    """Exact amount + same date + same ref → MATCHED with score >= 70."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "500.00", reference="REF001", normalized_reference="REF001"),
    ]
    bank_txns = [
        _txn(
            1,
            date(2026, 1, 5),
            "500.00",
            source=TransactionSource.BANK,
            reference="REF001",
            normalized_reference="REF001",
        ),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER, "ledger_test", "ledger.xlsx")
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK, "bank_test", "bank.xlsx")

    engine = ReconciliationEngine()
    run = engine.reconcile(ledger_wb, bank_wb)

    assert run.matched_count == 1
    assert run.review_count == 0
    assert run.unmatched_ledger_count == 0
    assert run.unmatched_bank_count == 0
    assert run.match_rate == 100.0


def test_engine_classifies_low_score_as_review() -> None:
    """Amount match + date window only → score 70 (amount 60 + date_window 10).

    With threshold at 70, score == 70 should be MATCHED. Score below 70 is REVIEW.
    Use a config with threshold=75 to force REVIEW.
    """
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "200.00"),
    ]
    bank_txns = [
        _txn(1, date(2026, 1, 7), "200.00", source=TransactionSource.BANK),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER)
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK)

    config = ReconciliationConfig(match_threshold=75.0)
    engine = ReconciliationEngine(config=config)
    run = engine.reconcile(ledger_wb, bank_wb)

    assert run.matched_count == 0
    assert run.review_count == 1
    assert run.review[0].result.status == "REVIEW"
    assert run.review[0].result.score < 75.0


def test_engine_tracks_unmatched_bank_transactions() -> None:
    """Bank transactions not claimed by any match are reported as unmatched."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "100.00", reference="REF1", normalized_reference="REF1"),
    ]
    bank_txns = [
        _txn(
            1,
            date(2026, 1, 5),
            "100.00",
            source=TransactionSource.BANK,
            reference="REF1",
            normalized_reference="REF1",
        ),
        _txn(2, date(2026, 1, 6), "999.99", source=TransactionSource.BANK),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER)
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK)

    engine = ReconciliationEngine()
    run = engine.reconcile(ledger_wb, bank_wb)

    assert run.matched_count == 1
    assert run.unmatched_bank_count == 1
    assert run.unmatched_bank[0].amount == Decimal("999.99")


def test_engine_produces_deterministic_results() -> None:
    """Same inputs → identical output on two runs."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "100.00", reference="A", normalized_reference="A"),
        _txn(2, date(2026, 1, 6), "200.00", reference="B", normalized_reference="B"),
    ]
    bank_txns = [
        _txn(
            1,
            date(2026, 1, 5),
            "100.00",
            source=TransactionSource.BANK,
            reference="A",
            normalized_reference="A",
        ),
        _txn(
            2,
            date(2026, 1, 6),
            "200.00",
            source=TransactionSource.BANK,
            reference="B",
            normalized_reference="B",
        ),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER)
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK)

    run1 = ReconciliationEngine().reconcile(ledger_wb, bank_wb)
    run2 = ReconciliationEngine().reconcile(ledger_wb, bank_wb)

    # run_ids differ (UUID), but match results are identical
    assert run1.matched_count == run2.matched_count
    assert run1.unmatched_ledger_count == run2.unmatched_ledger_count
    assert run1.unmatched_bank_count == run2.unmatched_bank_count
    assert run1.match_rate == run2.match_rate

    for p1, p2 in zip(run1.matched, run2.matched, strict=True):
        assert p1.ledger_transaction.row_number == p2.ledger_transaction.row_number
        assert p1.bank_transaction.row_number == p2.bank_transaction.row_number
        assert p1.result.score == p2.result.score


def test_deterministic_engine_matches_ordered_date_and_amount_pairs() -> None:
    """Deterministic mode follows date/amount order and skips nonmatching rows."""
    ledger_txns = [
        _txn(1, date(2026, 1, 1), "300.00"),
        _txn(2, date(2026, 1, 1), "200.00"),
        _txn(3, date(2026, 1, 2), "100.00"),
    ]
    bank_txns = [
        _txn(11, date(2026, 1, 1), "300.00", TransactionSource.BANK),
        _txn(12, date(2026, 1, 1), "250.00", TransactionSource.BANK),
        _txn(13, date(2026, 1, 2), "100.00", TransactionSource.BANK),
    ]

    run = ReconciliationEngine(
        ReconciliationConfig(reconciliation_mode="DETERMINISTIC")
    ).reconcile(_make_workbook(ledger_txns), _make_workbook(bank_txns, TransactionSource.BANK))

    assert run.matched_count == 2
    assert [pair.ledger_transaction.row_number for pair in run.matched] == [1, 3]
    assert [pair.bank_transaction.row_number for pair in run.matched] == [11, 13]
    assert run.unmatched_ledger_count == 1
    assert run.unmatched_bank_count == 1


def test_deterministic_engine_flags_amount_match_within_date_window_as_review() -> None:
    """Amount-exact near-match with date gap uses composite score → REVIEW under 70."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "200.00"),
        _txn(2, date(2026, 1, 6), "999.00"),
    ]
    bank_txns = [
        _txn(11, date(2026, 1, 7), "200.00", TransactionSource.BANK),
    ]

    run = ReconciliationEngine(
        ReconciliationConfig(reconciliation_mode="DETERMINISTIC", max_date_delta_days=2)
    ).reconcile(_make_workbook(ledger_txns), _make_workbook(bank_txns, TransactionSource.BANK))

    assert run.matched_count == 0
    assert run.review_count == 1
    assert run.review[0].ledger_transaction.row_number == 1
    assert run.review[0].bank_transaction.row_number == 11
    assert run.review[0].result.score < 70.0
    assert "deterministic_composite" in (run.review[0].result.reason or "")
    assert run.unmatched_ledger_count == 1
    assert run.unmatched_bank_count == 0


def test_engine_audit_trail_populated() -> None:
    """The audit logger should contain entries after a reconciliation run."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "100.00", reference="X", normalized_reference="X"),
    ]
    bank_txns = [
        _txn(
            1,
            date(2026, 1, 5),
            "100.00",
            source=TransactionSource.BANK,
            reference="X",
            normalized_reference="X",
        ),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER)
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK)

    audit = AuditLogger()
    engine = ReconciliationEngine(audit_logger=audit)
    engine.reconcile(ledger_wb, bank_wb)

    assert len(audit.entries) >= 3  # RUN_START + at least one match + RUN_COMPLETE
    types = [e.event_type for e in audit.entries]
    assert types[0] == "RUN_START"
    assert types[-1] == "RUN_COMPLETE"


def test_engine_summary_statistics() -> None:
    """Verify summary_dict produces expected keys and values."""
    ledger_txns = [
        _txn(1, date(2026, 1, 5), "300.00", reference="R", normalized_reference="R"),
        _txn(2, date(2026, 1, 6), "400.00"),
    ]
    bank_txns = [
        _txn(
            1,
            date(2026, 1, 5),
            "300.00",
            source=TransactionSource.BANK,
            reference="R",
            normalized_reference="R",
        ),
    ]

    ledger_wb = _make_workbook(ledger_txns, TransactionSource.LEDGER)
    bank_wb = _make_workbook(bank_txns, TransactionSource.BANK)

    engine = ReconciliationEngine()
    run = engine.reconcile(ledger_wb, bank_wb)

    summary = run.summary_dict()
    assert summary["total_ledger"] == 2
    assert summary["total_bank"] == 1
    assert summary["matched_count"] == 1
    assert summary["match_rate"] == 50.0


def test_engine_with_sample_data() -> None:
    """Integration test using real sample data files."""
    ledger_path = ROOT / "sample_data" / "ledger"
    bank_path = ROOT / "sample_data" / "bank"

    ledger_files = list(ledger_path.glob("*.xlsx"))
    bank_files = list(bank_path.glob("*.xlsx"))

    if not ledger_files or not bank_files:
        return  # Skip if sample data not available

    importer = TransactionImporter()
    ledger_wb = importer.import_ledger(ledger_files[0])
    bank_wb = importer.import_bank(bank_files[0])

    engine = ReconciliationEngine()
    run = engine.reconcile(ledger_wb, bank_wb)

    # Basic sanity checks — totals should match import counts
    assert run.total_ledger == len(ledger_wb.transactions)
    assert run.total_bank == len(bank_wb.transactions)
    assert run.matched_count + run.unmatched_ledger_count + run.review_count == run.total_ledger
    assert run.match_rate >= 0.0
    assert run.match_rate <= 100.0
