from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.app.engine.models.transaction import Transaction, TransactionSource


def test_transaction_is_immutable() -> None:
    transaction = Transaction(
        row_number=1,
        source=TransactionSource.LEDGER,
        transaction_date=date(2026, 1, 15),
        amount=Decimal("1250.50"),
        currency="USD",
    )

    with pytest.raises(ValidationError, match="frozen"):
        transaction.amount = Decimal("0.00")


def test_transaction_preserves_original_data_per_instance() -> None:
    first = Transaction(
        row_number=1,
        source=TransactionSource.LEDGER,
        transaction_date=date(2026, 1, 15),
        amount=Decimal("1250.50"),
        currency="USD",
        original_data={"batch": "A"},
    )
    second = Transaction(
        row_number=2,
        source=TransactionSource.BANK,
        transaction_date=date(2026, 1, 16),
        amount=Decimal("1250.50"),
        currency="USD",
    )

    assert first.original_data == {"batch": "A"}
    assert second.original_data == {}
