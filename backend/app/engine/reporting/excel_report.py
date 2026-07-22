"""Excel reconciliation report with a sequence-preserving variance workpaper.

Visual standards (enterprise workpaper):
- Gutter uses slate-teal ``#4F7F84`` with full cell borders so the separator
  grid remains visible on every row.
- Exception / unmatched fill is a soft peach four tints lighter than the
  prior ``#FCE4D6`` so status colour does not overpower content.
- Body cells never wrap text — row heights stay uniform for a consistent
  Outlook / print presentation. Wide columns + Excel ellipsis handle overflow.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path

import xlsxwriter  # type: ignore[import-untyped]
from xlsxwriter.format import Format  # type: ignore[import-untyped]
from xlsxwriter.workbook import Workbook  # type: ignore[import-untyped]
from xlsxwriter.worksheet import Worksheet  # type: ignore[import-untyped]

from backend.app.engine.audit.audit_logger import AuditLogger
from backend.app.engine.matcher.alignment_matcher import AlignedRow, align_transactions
from backend.app.engine.models.transaction import Transaction
from backend.app.engine.run import MatchedPair, ReconciliationRun

# Palette — light cyan family (header + gutter), soft exceptions.
# Prior #00B0F0 / #4F7F84 were too heavy; lightened for workpaper calm.
HEADER_FILL = "#9DDEF5"
HEADER_BORDER = "#6BB8D4"
GUTTER_FILL = "#B5E8F8"
GUTTER_BORDER = "#7EC8E0"
CELL_BORDER = "#D9D9D9"
# Four tints lighter than #FCE4D6 (FDE9DE → FDEEE6 → FEF3EE → FEF8F5).
EXCEPTION_FILL = "#FEF8F5"
REVIEW_FILL = "#FFF9E8"
ORDER_CONFLICT_FILL = "#E8F6FC"  # light cyan wash for lower-confidence matches
VARIANCE_FILL = "#FFF9E8"
ZERO_VARIANCE_FILL = "#E2F0D9"
SUBHEADER_FILL = "#E3F4FB"


class ExcelReportGenerator:
    """Produce a formatted, filterable Excel reconciliation workpaper."""

    def generate(
        self,
        run: ReconciliationRun,
        output_path: Path,
        audit: AuditLogger | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        workbook = xlsxwriter.Workbook(str(output_path))
        try:
            formats = _create_formats(workbook)
            _write_summary_sheet(workbook, run, formats)
            _write_side_by_side_sheet(workbook, run, formats)
            _write_matched_sheet(workbook, run.matched, "Matched", formats)
            _write_matched_sheet(workbook, run.review, "Review", formats, cyan_gutter=True)
            _write_unmatched_sheet(
                workbook, run.unmatched_ledger, "Unmatched Ledger", "Ledger", formats
            )
            _write_unmatched_sheet(workbook, run.unmatched_bank, "Unmatched Bank", "Bank", formats)
            if audit is not None:
                _write_audit_sheet(workbook, audit, formats)
        finally:
            workbook.close()
        return output_path.resolve()


class _Formats:
    def __init__(self, **kwargs: Format) -> None:
        self.__dict__.update(kwargs)


def _create_formats(workbook: Workbook) -> _Formats:
    """Build workbook formats: single-line cells, full gutter borders, soft exceptions."""
    cell = {
        "border": 1,
        "border_color": CELL_BORDER,
        "valign": "vcenter",
        "text_wrap": False,
    }
    return _Formats(
        title=workbook.add_format({"bold": True, "font_size": 14}),
        header=workbook.add_format(
            {
                "bold": True,
                "bg_color": HEADER_FILL,
                "font_color": "#000000",
                "border": 1,
                "border_color": HEADER_BORDER,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": False,
            }
        ),
        subheader=workbook.add_format(
            {
                "bold": True,
                "bg_color": SUBHEADER_FILL,
                "border": 1,
                "border_color": CELL_BORDER,
                "text_wrap": False,
            }
        ),
        text=workbook.add_format({**cell}),
        # Alias retained for call sites; intentionally does NOT wrap.
        body_text=workbook.add_format({**cell}),
        date=workbook.add_format({**cell, "num_format": "yyyy-mm-dd", "align": "center"}),
        currency=workbook.add_format(
            {**cell, "num_format": "#,##0.00;[Red]-#,##0.00", "align": "right"}
        ),
        variance=workbook.add_format(
            {
                **cell,
                "num_format": "#,##0.00;[Red]-#,##0.00",
                "bg_color": VARIANCE_FILL,
                "align": "right",
            }
        ),
        zero_variance=workbook.add_format(
            {
                **cell,
                "num_format": "#,##0.00",
                "bg_color": ZERO_VARIANCE_FILL,
                "align": "right",
            }
        ),
        review=workbook.add_format({**cell, "bg_color": REVIEW_FILL}),
        exception=workbook.add_format({**cell, "bg_color": EXCEPTION_FILL}),
        order_conflict=workbook.add_format({**cell, "bg_color": ORDER_CONFLICT_FILL}),
        # Full four-side borders so horizontal grid lines remain visible in the gutter.
        gutter=workbook.add_format(
            {
                "bg_color": GUTTER_FILL,
                "border": 1,
                "border_color": GUTTER_BORDER,
                "top": 1,
                "bottom": 1,
                "left": 1,
                "right": 1,
                "top_color": GUTTER_BORDER,
                "bottom_color": GUTTER_BORDER,
                "left_color": GUTTER_BORDER,
                "right_color": GUTTER_BORDER,
            }
        ),
        label=workbook.add_format({"bold": True, "align": "right"}),
        value=workbook.add_format({"align": "left"}),
        pct=workbook.add_format({"num_format": "0.00%", "align": "left"}),
        score=workbook.add_format({**cell, "num_format": "0.0", "align": "center"}),
    )


def _write_summary_sheet(workbook: Workbook, run: ReconciliationRun, fmt: _Formats) -> None:
    ws = workbook.add_worksheet("Summary")
    ws.set_column(0, 0, 31)
    ws.set_column(1, 1, 22)
    ws.write(0, 0, "Reconciliation Summary", fmt.title)
    rows = [
        ("Ledger file", run.ledger_file),
        ("Bank file", run.bank_file),
        ("Ledger transactions", run.total_ledger),
        ("Bank transactions", run.total_bank),
        ("Matched", run.matched_count),
        ("Review", run.review_count),
        ("Unmatched ledger", run.unmatched_ledger_count),
        ("Unmatched bank", run.unmatched_bank_count),
        ("Match rate", run.match_rate / 100),
        ("Matched ledger amount", run.total_matched_amount),
        ("Review ledger amount", run.total_review_amount),
        ("Unmatched ledger amount", run.total_unmatched_ledger_amount),
        ("Unmatched bank amount", run.total_unmatched_bank_amount),
    ]
    for row, (label, value) in enumerate(rows, 2):
        ws.write(row, 0, label, fmt.label)
        if label == "Match rate":
            ws.write(row, 1, value, fmt.pct)
        elif "amount" in label.lower():
            ws.write(row, 1, float(value), fmt.currency)
        else:
            ws.write(row, 1, value, fmt.value)


def _all_transactions(run: ReconciliationRun) -> tuple[list[Transaction], list[Transaction]]:
    ledger = [
        *(pair.ledger_transaction for pair in run.matched),
        *(pair.ledger_transaction for pair in run.review),
        *run.unmatched_ledger,
    ]
    bank = [
        *(pair.bank_transaction for pair in run.matched),
        *(pair.bank_transaction for pair in run.review),
        *run.unmatched_bank,
    ]
    return ledger, bank


def _write_side_by_side_sheet(workbook: Workbook, run: ReconciliationRun, fmt: _Formats) -> None:
    """Write the day-by-day, sequence-preserving variance analysis sheet."""
    ws = workbook.add_worksheet("Side-by-Side")
    headers = [
        "Ledger Row",
        "Ledger Date",
        "Ledger Reference",
        "Ledger Description",
        "Ledger Amount",
        "Ledger Status",
        "",
        "Bank Row",
        "Bank Date",
        "Bank Reference",
        "Bank Description",
        "Bank Amount",
        "Bank Status",
        "Variance",
        "Score",
        "Evidence",
        "Action",
    ]
    widths = [11, 12, 18, 36, 14, 13, 3, 11, 12, 18, 36, 14, 13, 12, 9, 40, 28]
    for col, (header, width) in enumerate(zip(headers, widths, strict=True)):
        ws.set_column(col, col, width)
        ws.write(0, col, header, fmt.gutter if col == 6 else fmt.header)
    ws.set_row(0, 22)
    ws.freeze_panes(1, 0)

    ledger, bank = _all_transactions(run)
    aligned = align_transactions(ledger, bank, run.matched, run.review)
    evidence_by_ledger_row: dict[int, tuple[float, str]] = {}
    for pair in (*run.matched, *run.review):
        evidence_by_ledger_row[pair.ledger_transaction.row_number] = (
            pair.result.score,
            pair.result.reason,
        )
    for row_number, row in enumerate(aligned, 1):
        score, evidence = (
            evidence_by_ledger_row.get(row.ledger.row_number, (None, ""))
            if row.ledger is not None
            else (None, "")
        )
        _write_alignment_row(ws, row_number, row, fmt, score, evidence)
        ws.set_row(row_number, 18)

    last_row = max(len(aligned), 1)
    ws.autofilter(0, 0, last_row, len(headers) - 1)
    ws.conditional_format(
        1,
        13,
        last_row,
        13,
        {"type": "cell", "criteria": "!=", "value": 0, "format": fmt.exception},
    )


def _write_alignment_row(
    ws: Worksheet,
    row_number: int,
    row: AlignedRow,
    fmt: _Formats,
    score: float | None,
    evidence: str,
) -> None:
    if row.status == "MATCHED":
        side_format = fmt.text
    elif row.status == "REVIEW":
        side_format = fmt.review
    elif row.status == "ORDER_CONFLICT":
        side_format = fmt.order_conflict
    else:
        side_format = fmt.exception
    _write_transaction(ws, row_number, 0, row.ledger, _side_status(row, "ledger"), side_format, fmt)
    ws.write_blank(row_number, 6, None, fmt.gutter)
    _write_transaction(ws, row_number, 7, row.bank, _side_status(row, "bank"), side_format, fmt)
    variance_format = fmt.zero_variance if row.variance == Decimal("0") else fmt.variance
    if row.variance is not None:
        ws.write_number(row_number, 13, float(row.variance), variance_format)
    else:
        ws.write_blank(row_number, 13, None, variance_format)
    if score is not None:
        ws.write_number(row_number, 14, score, fmt.score)
    else:
        ws.write_blank(row_number, 14, None, fmt.score)
    ws.write(row_number, 15, evidence, fmt.body_text)
    ws.write(row_number, 16, row.action, side_format)


def _side_status(row: AlignedRow, side: str) -> str:
    if side == "ledger" and row.ledger is None or side == "bank" and row.bank is None:
        return ""
    if row.status == "LEDGER_ONLY":
        return "UNMATCHED"
    if row.status == "BANK_ONLY":
        return "UNMATCHED"
    return row.status


def _write_transaction(
    ws: Worksheet,
    row: int,
    start_col: int,
    transaction: Transaction | None,
    status: str,
    cell_format: Format,
    fmt: _Formats,
) -> None:
    if transaction is None:
        for col in range(start_col, start_col + 6):
            ws.write_blank(row, col, None, cell_format)
        return
    ws.write_number(row, start_col, transaction.row_number, cell_format)
    ws.write_datetime(row, start_col + 1, transaction.transaction_date, fmt.date)
    ws.write(row, start_col + 2, transaction.reference or "", cell_format)
    ws.write(row, start_col + 3, transaction.description or "", fmt.body_text)
    ws.write_number(row, start_col + 4, float(transaction.amount), fmt.currency)
    ws.write(row, start_col + 5, status, cell_format)


def _write_matched_sheet(
    workbook: Workbook,
    pairs: Iterable[MatchedPair],
    name: str,
    fmt: _Formats,
    cyan_gutter: bool = False,
) -> None:
    ws = workbook.add_worksheet(name)
    headers = [
        "Ledger Row",
        "Ledger Date",
        "Ledger Reference",
        "Ledger Description",
        "Ledger Amount",
        "Bank Row",
        "Bank Date",
        "Bank Reference",
        "Bank Description",
        "Bank Amount",
        "Variance",
        "Score",
        "Reason",
    ]
    if cyan_gutter:
        headers.insert(5, "")
    for col, header in enumerate(headers):
        ws.write(0, col, header, fmt.gutter if cyan_gutter and col == 5 else fmt.header)
    ws.set_column(0, len(headers) - 1, 16)
    ws.set_column(3, 3, 36)
    ws.set_column(9 if cyan_gutter else 8, 9 if cyan_gutter else 8, 36)
    if cyan_gutter:
        ws.set_column(5, 5, 3)
    ws.set_row(0, 22)
    pairs_list = list(pairs)
    for row, pair in enumerate(pairs_list, 1):
        _write_pair(ws, row, pair, fmt, cyan_gutter)
        ws.set_row(row, 18)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(len(pairs_list), 1), len(headers) - 1)


def _write_pair(
    ws: Worksheet, row: int, pair: MatchedPair, fmt: _Formats, gutter: bool = False
) -> None:
    ledger, bank = pair.ledger_transaction, pair.bank_transaction
    values = [
        ledger.row_number,
        ledger.transaction_date,
        ledger.reference or "",
        ledger.description or "",
        float(ledger.amount),
        bank.row_number,
        bank.transaction_date,
        bank.reference or "",
        bank.description or "",
        float(bank.amount),
        float(pair.result.variance),
        pair.result.score,
        pair.result.reason,
    ]
    formats = [
        fmt.text,
        fmt.date,
        fmt.text,
        fmt.body_text,
        fmt.currency,
        fmt.text,
        fmt.date,
        fmt.text,
        fmt.body_text,
        fmt.currency,
        fmt.variance,
        fmt.score,
        fmt.body_text,
    ]
    offset = 0
    for col, (value, cell_format) in enumerate(zip(values, formats, strict=True)):
        if gutter and col == 5:
            ws.write_blank(row, 5, None, fmt.gutter)
            offset = 1
        if isinstance(value, Decimal):
            ws.write_number(row, col + offset, float(value), cell_format)
        else:
            ws.write(row, col + offset, value, cell_format)


def _write_unmatched_sheet(
    workbook: Workbook, transactions: Iterable[Transaction], name: str, side: str, fmt: _Formats
) -> None:
    ws = workbook.add_worksheet(name)
    headers = [f"{side} Row", "Date", "Reference", "Description", "Amount", "Currency", "Action"]
    for col, header in enumerate(headers):
        ws.write(0, col, header, fmt.header)
    ws.set_row(0, 22)
    transaction_list = list(transactions)
    for row, transaction in enumerate(transaction_list, 1):
        values = [
            transaction.row_number,
            transaction.transaction_date,
            transaction.reference or "",
            transaction.description or "",
            float(transaction.amount),
            transaction.currency,
            f"Investigate: missing from {'bank' if side == 'Ledger' else 'ledger'}",
        ]
        formats = [
            fmt.exception,
            fmt.date,
            fmt.exception,
            fmt.exception,
            fmt.currency,
            fmt.exception,
            fmt.exception,
        ]
        for col, (value, cell_format) in enumerate(zip(values, formats, strict=True)):
            if col == 1:
                ws.write_datetime(row, col, value, fmt.date)
            elif col == 4:
                ws.write_number(row, col, float(value), fmt.currency)
            else:
                ws.write(row, col, value, cell_format)
        ws.set_row(row, 18)
    ws.set_column(0, 0, 12)
    ws.set_column(1, 1, 12)
    ws.set_column(2, 2, 20)
    ws.set_column(3, 3, 40)
    ws.set_column(4, 4, 15)
    ws.set_column(5, 5, 11)
    ws.set_column(6, 6, 34)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(len(transaction_list), 1), len(headers) - 1)


def _write_audit_sheet(workbook: Workbook, audit: AuditLogger, fmt: _Formats) -> None:
    ws = workbook.add_worksheet("Audit Trail")
    headers = ["Timestamp", "Event", "Ledger Row", "Bank Row", "Score", "Status", "Reason"]
    for col, header in enumerate(headers):
        ws.write(0, col, header, fmt.header)
    ws.set_row(0, 22)
    entries = audit.entries
    for row, entry in enumerate(entries, 1):
        values = [
            entry.timestamp,
            entry.event_type,
            entry.ledger_row,
            entry.bank_row,
            entry.score,
            entry.status,
            entry.reason,
        ]
        for col, value in enumerate(values):
            ws.write(row, col, value, fmt.text if col != 4 else fmt.score)
        ws.set_row(row, 18)
    ws.set_column(0, 0, 28)
    ws.set_column(1, 1, 18)
    ws.set_column(2, 4, 12)
    ws.set_column(5, 5, 14)
    ws.set_column(6, 6, 48)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(len(entries), 1), len(headers) - 1)
