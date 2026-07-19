from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class TransactionSource(str, Enum):
    LEDGER = "ledger"
    BANK = "bank"


class Transaction(BaseModel):
    model_config = ConfigDict(frozen=True)

    row_number: int

    source: TransactionSource

    transaction_date: date

    amount: Decimal

    currency: str

    reference: Optional[str] = None

    description: Optional[str] = None

    normalized_reference: Optional[str] = None

    normalized_description: Optional[str] = None

    debit: Optional[Decimal] = None

    credit: Optional[Decimal] = None

    balance: Optional[Decimal] = None

    account: Optional[str] = None

    document_number: Optional[str] = None

    original_data: dict[str, object] = Field(default_factory=dict)
