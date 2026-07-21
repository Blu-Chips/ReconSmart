"""Tests for residual soft-match and order-conflict modules."""

from datetime import date
from decimal import Decimal

from backend.app.engine.config import (
    MatchFeatures,
    OrderConflictPolicy,
    ReconciliationConfig,
    ResidualMatchPolicy,
)
from backend.app.engine.importer.transaction_importer import ImportedWorkbook
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.matcher.order_conflict import apply_order_conflict_scores
from backend.app.engine.matcher.residual_matcher import ResidualMatcher
from backend.app.engine.models.transaction import Transaction, TransactionSource
from backend.app.engine.reconciliation_engine import ReconciliationEngine
from backend.app.engine.run import MatchedPair
from pathlib import Path


def _txn(
    row: int,
    day: int,
    amount: str,
    source: TransactionSource = TransactionSource.LEDGER,
    reference: str | None = None,
    description: str | None = None,
) -> Transaction:
    return Transaction(
        row_number=row,
        source=source,
        transaction_date=date(2026, 1, day),
        amount=Decimal(amount),
        currency="USD",
        reference=reference,
        normalized_reference=reference,
        description=description,
        normalized_description=description.upper() if description else None,
    )


def _wb(txns: list[Transaction], source: TransactionSource, name: str) -> ImportedWorkbook:
    return ImportedWorkbook(
        profile_name="test",
        source=source,
        source_file=Path(name),
        worksheet_name="Sheet1",
        row_count=len(txns),
        column_count=5,
        transactions=txns,
    )


def test_residual_matcher_pairs_close_amount_date_and_shared_words() -> None:
    ledger = [
        _txn(1, 1, "100.00", description="ACME SUPPLIER INVOICE", reference="PAY1"),
    ]
    bank = [
        _txn(
            11,
            6,
            "102.50",
            TransactionSource.BANK,
            description="ACME SUPPLIER SETTLEMENT",
            reference="BNK1",
        ),
    ]
    results = ResidualMatcher().match(ledger, bank, ResidualMatchPolicy())
    assert len(results) == 1
    assert results[0].status == "MATCHED"
    assert results[0].score >= 70.0
    assert "residual_soft" in results[0].reason


def test_residual_matcher_rejects_insufficient_token_overlap() -> None:
    ledger = [_txn(1, 1, "100.00", description="ALPHA BRAVO")]
    bank = [
        _txn(11, 2, "100.00", TransactionSource.BANK, description="ZULU YANKEE"),
    ]
    assert ResidualMatcher().match(ledger, bank) == []


def test_order_conflict_lowers_score_but_keeps_match() -> None:
    # Crossing: L1→B2, L2→B1 when sorted by date/amount.
    l1 = _txn(1, 1, "200")
    l2 = _txn(2, 2, "100")
    b1 = _txn(11, 1, "100", TransactionSource.BANK)
    b2 = _txn(12, 2, "200", TransactionSource.BANK)
    pairs = [
        MatchedPair(l1, b2, MatchResult(1, 12, 90.0, "MATCHED", Decimal("0"), "primary")),
        MatchedPair(l2, b1, MatchResult(2, 11, 90.0, "MATCHED", Decimal("0"), "primary")),
    ]
    updated = apply_order_conflict_scores(pairs, OrderConflictPolicy(score_penalty=15.0))
    assert all(p.result.status == "MATCHED" for p in updated)
    assert all(p.result.score == 75.0 for p in updated)
    assert all("order_conflict" in p.result.reason for p in updated)


def test_engine_residual_stage_promotes_soft_matches() -> None:
    ledger = [
        _txn(1, 1, "500.00", reference="EXACT", description="WIRE OUT"),
        _txn(2, 3, "250.00", description="GLOBAL TRADING DESK FEE"),
    ]
    bank = [
        _txn(
            11,
            1,
            "500.00",
            TransactionSource.BANK,
            reference="EXACT",
            description="WIRE OUT",
        ),
        _txn(
            12,
            8,
            "253.00",
            TransactionSource.BANK,
            description="GLOBAL TRADING DESK",
        ),
    ]
    config = ReconciliationConfig(
        features=MatchFeatures(
            enable_residual_soft_match=True,
            enable_order_conflict_match=True,
            enable_cross_field_text=True,
        )
    )
    run = ReconciliationEngine(config).reconcile(
        _wb(ledger, TransactionSource.LEDGER, "l.xlsx"),
        _wb(bank, TransactionSource.BANK, "b.xlsx"),
    )
    assert run.matched_count >= 2
    residual_reasons = [p.result.reason for p in run.matched if "residual_soft" in p.result.reason]
    assert residual_reasons
