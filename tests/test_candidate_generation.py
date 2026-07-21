from datetime import date
from decimal import Decimal
from pathlib import Path

from backend.app.engine.importer.profiles import BROWN_BROWN_PROFILE, BROWN_GREEN_PROFILE
from backend.app.engine.importer.transaction_importer import TransactionImporter
from backend.app.engine.matcher.candidate_generator import CandidateGenerator
from backend.app.engine.matcher.exact_matcher import ExactMatcher
from backend.app.engine.models.transaction import Transaction, TransactionSource


ROOT = Path(__file__).resolve().parents[1]


def _transaction(
    row_number: int,
    transaction_date: date,
    amount: str,
    reference: str | None = None,
    normalized_reference: str | None = None,
    description: str | None = None,
    normalized_description: str | None = None,
    source: TransactionSource = TransactionSource.LEDGER,
) -> Transaction:
    return Transaction(
        row_number=row_number,
        source=source,
        transaction_date=transaction_date,
        amount=Decimal(amount),
        currency="USD",
        reference=reference,
        normalized_reference=normalized_reference,
        description=description,
        normalized_description=normalized_description,
    )


def test_candidate_generator_prefers_reference_and_date_evidence() -> None:
    generator = CandidateGenerator()
    ledger = [
        _transaction(
            row_number=10,
            transaction_date=date(2026, 1, 2),
            amount="100.00",
            reference="Ref-001",
            normalized_reference="REF001",
            description="Cash sale",
            normalized_description="CASH SALE",
        )
    ]
    bank = [
        _transaction(
            row_number=20,
            transaction_date=date(2026, 1, 2),
            amount="100.00",
            reference="REF001",
            normalized_reference="REF001",
            description="Cash sale",
            normalized_description="CASH SALE",
            source=TransactionSource.BANK,
        ),
        _transaction(
            row_number=21,
            transaction_date=date(2026, 1, 4),
            amount="100.00",
            source=TransactionSource.BANK,
        ),
    ]

    candidates = generator.generate(ledger, bank)

    assert len(candidates) == 2
    assert candidates[0].ledger_row_number == 10
    assert candidates[0].bank_row_number == 20
    assert candidates[0].score == 105.0
    assert candidates[0].reasons == (
        "amount_exact",
        "reference_exact",
        "date_exact",
        "description_exact",
    )


def test_exact_matcher_uses_best_candidate_per_ledger_row() -> None:
    matcher = ExactMatcher()
    ledger = [
        _transaction(
            row_number=10,
            transaction_date=date(2026, 1, 2),
            amount="100.00",
            reference="Ref-001",
            normalized_reference="REF001",
            description="Cash sale",
            normalized_description="CASH SALE",
        )
    ]
    bank = [
        _transaction(
            row_number=20,
            transaction_date=date(2026, 1, 4),
            amount="100.00",
            source=TransactionSource.BANK,
        ),
        _transaction(
            row_number=21,
            transaction_date=date(2026, 1, 2),
            amount="100.00",
            reference="REF001",
            normalized_reference="REF001",
            description="Cash sale",
            normalized_description="CASH SALE",
            source=TransactionSource.BANK,
        ),
    ]

    results = matcher.match(ledger, bank)

    assert len(results) == 1
    assert results[0].status == "MATCHED"
    assert results[0].ledger_index == 10
    assert results[0].bank_index == 21
    assert results[0].reason == "amount_exact, reference_exact, date_exact, description_exact"


def test_candidate_generator_builds_candidates_from_brown_expected_fixture() -> None:
    importer = TransactionImporter()
    path = ROOT / "sample_data" / "expected" / "SAGE300_BROWN_I&M USD_DEC 2025.xlsx"
    green = importer.import_with_profile(path, BROWN_GREEN_PROFILE)
    brown = importer.import_with_profile(path, BROWN_BROWN_PROFILE)

    candidates = CandidateGenerator().generate(green.transactions[:5], brown.transactions[:5])

    assert candidates
    assert candidates[0].amount == Decimal("6549.2")
    assert "date_exact" in candidates[0].reasons


def test_candidate_scores_ledger_reference_embedded_in_bank_description() -> None:
    """Bank narrations often carry the ledger reference — that is match evidence."""
    generator = CandidateGenerator()
    ledger = [
        _transaction(
            row_number=10,
            transaction_date=date(2026, 1, 2),
            amount="1500.00",
            reference="FT26012ABC",
            normalized_reference="FT26012ABC",
            description="Supplier payment",
            normalized_description="SUPPLIER PAYMENT",
        )
    ]
    bank = [
        _transaction(
            row_number=20,
            transaction_date=date(2026, 1, 3),
            amount="1500.00",
            description="EFT FT26012ABC VENDOR SETTLEMENT",
            normalized_description="EFT FT26012ABC VENDOR SETTLEMENT",
            source=TransactionSource.BANK,
        )
    ]

    candidates = generator.generate(ledger, bank, max_date_delta_days=2)

    assert len(candidates) == 1
    assert "ref_in_bank_description" in candidates[0].reasons
    assert candidates[0].score >= 80.0  # 60 amount + 20 ref-in-desc + 10 date window
