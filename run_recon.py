"""Thin launcher that delegates to the production Typer CLI.

Prefer double-clicking ``run_recon.bat``, which auto-detects files in
``input/``.  This module remains for scripted / IDE use.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="ReconSmart Enterprise Reconciliation Tool")
    parser.add_argument("--ledger", required=True, help="Path to Ledger Excel file")
    parser.add_argument("--bank", required=True, help="Path to Bank Excel file")
    parser.add_argument(
        "--output",
        default="output",
        help="Output directory (default: output)",
    )
    parser.add_argument(
        "--mode",
        default="SCORING",
        choices=["SCORING", "DETERMINISTIC", "scoring", "deterministic"],
        help="Reconciliation mode",
    )
    parser.add_argument("--threshold", type=float, default=70.0, help="Match threshold")
    parser.add_argument("--verbose", action="store_true", help="DEBUG logging")
    args = parser.parse_args()

    # Ensure repo root is importable when launched as a script.
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from backend.app.main import app

    ledger = Path(args.ledger)
    bank = Path(args.bank)
    if not ledger.exists():
        print(f"Error: Ledger file not found at {ledger}")
        sys.exit(1)
    if not bank.exists():
        print(f"Error: Bank file not found at {bank}")
        sys.exit(1)

    cli_args = [
        "reconcile",
        "--ledger",
        str(ledger),
        "--bank",
        str(bank),
        "--output",
        str(args.output),
        "--mode",
        args.mode.upper(),
        "--threshold",
        str(args.threshold),
    ]
    if args.verbose:
        cli_args.append("--verbose")

    print("--- ReconSmart Enterprise Reconciliation ---")
    print(f"Ledger: {ledger.name}")
    print(f"Bank:   {bank.name}")
    print("--------------------------------------------")
    app(args=cli_args, standalone_mode=True)


if __name__ == "__main__":
    main()
