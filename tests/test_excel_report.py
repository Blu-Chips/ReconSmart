"""Tests for the Excel reconciliation report generator."""

import tempfile
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import openpyxl  # type: ignore[import-untyped]

from backend.app.engine.audit.audit_logger import AuditLogger
from backend.app.engine.config import ReconciliationConfig
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.models.transaction import Transaction, TransactionSource
from backend.app.engine.reporting.excel_report import ExcelReportGenerator
from backend.app.engine.run import MatchedPair, ReconciliationRun


def _txn(
    row: int,
    amount: str,
    source: TransactionSource = TransactionSource.LEDGER,
) -> Transaction:
    return Transaction(
        row_number=row,
        source=source,
        transaction_date=date(2026, 1, 15),
        amount=Decimal(amount),
        currency="USD",
        reference=f"REF{row}",
        description=f"Transaction {row}",
    )


def _make_run(
    matched_count: int = 2,
    review_count: int = 1,
    unmatched_ledger: int = 1,
    unmatched_bank: int = 1,
) -> ReconciliationRun:
    """Build a minimal ReconciliationRun for report testing."""
    matched = tuple(
        MatchedPair(
            ledger_transaction=_txn(i, f"{100 * (i + 1)}.00"),
            bank_transaction=_txn(i + 100, f"{100 * (i + 1)}.00", TransactionSource.BANK),
            result=MatchResult(
                ledger_index=i,
                bank_index=i + 100,
                score=85.0,
                variance=Decimal("0"),
                status="MATCHED",
                reason="amount_exact, reference_exact, date_exact",
            ),
        )
        for i in range(matched_count)
    )
    review = tuple(
        MatchedPair(
            ledger_transaction=_txn(50 + i, f"{50 * (i + 1)}.00"),
            bank_transaction=_txn(150 + i, f"{50 * (i + 1)}.00", TransactionSource.BANK),
            result=MatchResult(
                ledger_index=50 + i,
                bank_index=150 + i,
                score=65.0,
                variance=Decimal("0"),
                status="REVIEW",
                reason="amount_exact, date_window",
            ),
        )
        for i in range(review_count)
    )

    return ReconciliationRun(
        run_id="test-report-run",
        started_at=datetime(2026, 1, 15, 10, 0, 0, tzinfo=timezone.utc),
        completed_at=datetime(2026, 1, 15, 10, 0, 5, tzinfo=timezone.utc),
        config=ReconciliationConfig(),
        ledger_file="test_ledger.xlsx",
        bank_file="test_bank.xlsx",
        ledger_profile="ledger_default",
        bank_profile="bank_default",
        matched=matched,
        review=review,
        unmatched_ledger=tuple(_txn(200 + i, "999.00") for i in range(unmatched_ledger)),
        unmatched_bank=tuple(
            _txn(300 + i, "777.00", TransactionSource.BANK) for i in range(unmatched_bank)
        ),
        total_ledger=matched_count + review_count + unmatched_ledger,
        total_bank=matched_count + review_count + unmatched_bank,
    )


def test_report_generates_valid_xlsx() -> None:
    """Report generates a .xlsx file that openpyxl can open."""
    run = _make_run()
    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        result = generator.generate(run, path)
        assert result.exists()

        wb = openpyxl.load_workbook(str(result))
        assert len(wb.sheetnames) >= 5
        wb.close()


def test_report_sheet_names() -> None:
    """Verify the expected sheets are present."""
    run = _make_run()
    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        generator.generate(run, path)

        wb = openpyxl.load_workbook(str(path))
        expected = {"Summary", "Matched", "Review", "Unmatched Ledger", "Unmatched Bank"}
        assert expected.issubset(set(wb.sheetnames))
        wb.close()


def test_report_matched_row_count() -> None:
    """Matched sheet should have header + N data rows."""
    run = _make_run(matched_count=3)
    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        generator.generate(run, path)

        wb = openpyxl.load_workbook(str(path))
        ws = wb["Matched"]
        # openpyxl max_row includes header
        data_rows = ws.max_row - 1
        assert data_rows == 3
        wb.close()


def test_report_freezes_header_rows_on_data_sheets() -> None:
    """Data-sheet headers remain visible while users scroll."""
    run = _make_run()
    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        generator.generate(run, path)

        wb = openpyxl.load_workbook(str(path))
        for sheet_name in (
            "Side-by-Side",
            "Matched",
            "Review",
            "Unmatched Ledger",
            "Unmatched Bank",
        ):
            assert wb[sheet_name].freeze_panes == "A2"
        wb.close()


def test_report_includes_side_by_side_sequence_alignment_and_gutter() -> None:
    """Side-by-Side gives one-sided gaps and preserves subsequent alignment."""
    matched_ledger = _txn(1, "100.00")
    matched_bank = _txn(101, "100.00", TransactionSource.BANK)
    ledger_only = _txn(2, "999.00")
    bank_only = _txn(301, "777.00", TransactionSource.BANK)
    run = ReconciliationRun(
        run_id="side-by-side",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        config=ReconciliationConfig(),
        ledger_file="ledger.xlsx",
        bank_file="bank.xlsx",
        ledger_profile="ledger",
        bank_profile="bank",
        matched=(
            MatchedPair(
                matched_ledger, matched_bank, MatchResult(1, 101, 100, "MATCHED", Decimal("0"))
            ),
        ),
        unmatched_ledger=(ledger_only,),
        unmatched_bank=(bank_only,),
        total_ledger=2,
        total_bank=2,
    )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        ExcelReportGenerator().generate(run, path)
        wb = openpyxl.load_workbook(str(path))
        ws = wb["Side-by-Side"]
        assert ws.freeze_panes == "A2"
        # 17 columns A–Q (includes Score, Evidence, Action).
        assert ws.auto_filter.ref == "A1:Q4"
        assert ws.cell(1, 7).value is None  # light-cyan separator gutter
        assert ws.cell(2, 1).value == 1 and ws.cell(2, 8).value == 101
        # One-sided exceptions have a blank opposite side, not a shifted pair.
        gap_rows = [(ws.cell(r, 1).value, ws.cell(r, 8).value) for r in range(2, 5)]
        assert (2, None) in gap_rows
        assert (None, 301) in gap_rows
        # Design contract: light cyan gutter #B5E8F8 with full borders.
        assert ws.cell(2, 7).fill.fgColor.rgb in {"FFB5E8F8", "B5E8F8"}
        # Exception peach is four tints softer than the prior #FCE4D6.
        assert ws.cell(3, 1).fill.fgColor.rgb in {"FFFEF8F5", "FEF8F5"}
        # Body description cells must not wrap (uniform row height / Outlook).
        assert ws.cell(2, 4).alignment.wrapText in (False, None)
        wb.close()


def test_report_includes_audit_sheet() -> None:
    """When an AuditLogger is provided, the Audit Trail sheet is included."""
    run = _make_run()
    audit = AuditLogger()
    audit.log_run_start("test", {}, {}, {})
    audit.log_run_complete("test", {"matched": 2})

    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.xlsx"
        generator.generate(run, path, audit)

        wb = openpyxl.load_workbook(str(path))
        assert "Audit Trail" in wb.sheetnames
        ws = wb["Audit Trail"]
        data_rows = ws.max_row - 1
        assert data_rows == 2  # RUN_START + RUN_COMPLETE
        wb.close()


def test_report_creates_parent_directories() -> None:
    """Output path parent directories are created automatically."""
    run = _make_run(matched_count=0, review_count=0, unmatched_ledger=0, unmatched_bank=0)
    generator = ExcelReportGenerator()

    with tempfile.TemporaryDirectory() as tmp:
        nested = Path(tmp) / "deep" / "nested" / "dir" / "report.xlsx"
        result = generator.generate(run, nested)
        assert result.exists()
