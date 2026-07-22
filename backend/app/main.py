"""ReconSmart CLI — entry point for reconciliation runs.

Usage::

    uv run python -m backend.app.main reconcile \\
        --ledger sample_data/ledger/USD_LEDGER*.xlsx \\
        --bank   sample_data/bank/USD_BANK*.xlsx

    uv run python -m backend.app.main import \\
        --file sample_data/ledger/USD_LEDGER*.xlsx \\
        --profile ledger

    uv run python -m backend.app.main version
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

# Allow running as ``python backend/app/main.py`` without package install.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import typer
from loguru import logger

from backend.app.core.logging import setup_logging
from backend.app.engine.audit.audit_logger import AuditLogger
from backend.app.engine.config import ReconciliationConfig
from backend.app.engine.importer.profiles import (
    BANK_PROFILE,
    BROWN_BROWN_PROFILE,
    BROWN_GREEN_PROFILE,
    LEDGER_PROFILE,
)
from backend.app.engine.importer.transaction_importer import TransactionImporter
from backend.app.engine.models.transaction import TransactionSource
from backend.app.engine.reconciliation_engine import ReconciliationEngine
from backend.app.engine.reporting.excel_report import ExcelReportGenerator

app = typer.Typer(
    name="reconsmart",
    help="ReconSmart — Enterprise-grade financial reconciliation engine.",
    no_args_is_help=True,
)

_VERSION = "0.1.0"


@app.command()
def reconcile(
    ledger: Path = typer.Option(
        ...,
        "--ledger",
        "-l",
        help="Path to the ledger Excel file (.xlsx).",
        exists=True,
        readable=True,
    ),
    bank: Path = typer.Option(
        ...,
        "--bank",
        "-b",
        help="Path to the bank statement Excel file (.xlsx).",
        exists=True,
        readable=True,
    ),
    output: Path = typer.Option(
        Path("output"),
        "--output",
        "-o",
        help="Output directory for report and audit files.",
    ),
    threshold: float = typer.Option(
        70.0,
        "--threshold",
        "-t",
        help="Minimum score to classify as MATCHED (below = REVIEW).",
    ),
    mode: str = typer.Option(
        "SCORING",
        "--mode",
        "-m",
        help="Reconciliation mode: 'SCORING' or 'DETERMINISTIC'.",
    ),
    input_format: str = typer.Option(
        "standard",
        "--input-format",
        help="Input layout: 'standard' or the paired Sage benchmark 'brown'.",
    ),
    max_date_delta: int = typer.Option(
        2,
        "--max-date-delta",
        help="Maximum calendar-day gap for date-window matching.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Enable DEBUG-level logging.",
    ),
) -> None:
    """Run a full reconciliation: import → match → report → audit."""
    setup_logging(level="DEBUG" if verbose else "INFO")

    normalized_mode = mode.upper()
    if normalized_mode not in {"SCORING", "DETERMINISTIC"}:
        raise typer.BadParameter("Choose SCORING or DETERMINISTIC.", param_hint="--mode")
    normalized_format = input_format.lower()
    if normalized_format not in {"standard", "brown"}:
        raise typer.BadParameter("Choose standard or brown.", param_hint="--input-format")

    config = ReconciliationConfig(
        max_date_delta_days=max_date_delta,
        match_threshold=threshold,
        reconciliation_mode=normalized_mode,  # type: ignore[arg-type]
    )
    audit = AuditLogger()
    engine = ReconciliationEngine(config=config, audit_logger=audit)
    importer = TransactionImporter()

    logger.info("Importing ledger: {}", ledger.name)
    if normalized_format == "brown":
        ledger_wb = importer.import_with_profile(ledger, BROWN_GREEN_PROFILE)
        bank_wb = importer.import_with_profile(
            ledger,
            replace(BROWN_BROWN_PROFILE, source=TransactionSource.BANK),
        )
    else:
        ledger_wb = importer.import_ledger(ledger)
        logger.info("Importing bank: {}", bank.name)
        bank_wb = importer.import_bank(bank)

    logger.info(
        "Ledger imported | sheet={} | rows={} | transactions={}",
        ledger_wb.worksheet_name,
        ledger_wb.row_count,
        len(ledger_wb.transactions),
    )
    logger.info(
        "Bank imported | sheet={} | rows={} | transactions={}",
        bank_wb.worksheet_name,
        bank_wb.row_count,
        len(bank_wb.transactions),
    )

    # --- Reconcile ---
    run = engine.reconcile(ledger_wb, bank_wb)

    # --- Write outputs ---
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / f"reconciliation_{run.run_id[:8]}.xlsx"
    audit_path = output / f"audit_{run.run_id[:8]}.jsonl"

    report_gen = ExcelReportGenerator()
    report_gen.generate(run, report_path, audit)
    audit.to_jsonl(audit_path)

    # --- Print summary ---
    typer.echo("")
    typer.echo("=" * 60)
    typer.echo("  ReconSmart Reconciliation Complete")
    typer.echo("=" * 60)
    typer.echo(f"  Run ID       : {run.run_id[:8]}…")
    typer.echo(f"  Ledger       : {run.ledger_file} ({run.total_ledger} txns)")
    typer.echo(f"  Bank         : {run.bank_file} ({run.total_bank} txns)")
    typer.echo("-" * 60)
    typer.echo(f"  Matched      : {run.matched_count}")
    typer.echo(f"  Review       : {run.review_count}")
    typer.echo(f"  Unmatched Ledger : {run.unmatched_ledger_count}")
    typer.echo(f"  Unmatched Bank   : {run.unmatched_bank_count}")
    typer.echo(f"  Match Rate   : {run.match_rate}%")
    typer.echo("-" * 60)
    typer.echo(f"  Report       : {report_path}")
    typer.echo(f"  Audit Log    : {audit_path}")
    typer.echo("=" * 60)


@app.command(name="import")
def import_file(
    file: Path = typer.Option(
        ...,
        "--file",
        "-f",
        help="Path to an Excel file (.xlsx) to import.",
        exists=True,
        readable=True,
    ),
    profile: str = typer.Option(
        "ledger",
        "--profile",
        "-p",
        help="Import profile: 'ledger' or 'bank'.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Enable DEBUG-level logging.",
    ),
) -> None:
    """Import a single Excel file and print transaction statistics."""
    setup_logging(level="DEBUG" if verbose else "INFO")

    profiles = {"ledger": LEDGER_PROFILE, "bank": BANK_PROFILE}
    selected = profiles.get(profile.lower())
    if selected is None:
        typer.echo(f"Unknown profile '{profile}'. Choose: {', '.join(profiles)}")
        raise typer.Exit(code=1)

    importer = TransactionImporter()
    workbook = importer.import_with_profile(file, selected)

    typer.echo("")
    typer.echo(f"  File         : {file.name}")
    typer.echo(f"  Profile      : {workbook.profile_name}")
    typer.echo(f"  Sheet        : {workbook.worksheet_name}")
    typer.echo(f"  Rows         : {workbook.row_count}")
    typer.echo(f"  Columns      : {workbook.column_count}")
    typer.echo(f"  Transactions : {len(workbook.transactions)}")


@app.command()
def version() -> None:
    """Print ReconSmart version."""
    typer.echo(f"ReconSmart v{_VERSION}")


def main() -> None:
    """Entry point for ``python -m backend.app.main``."""
    app()


if __name__ == "__main__":
    main()
