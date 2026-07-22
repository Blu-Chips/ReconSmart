from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from backend.app.engine.models.transaction import TransactionSource


AmountStrategy = Literal["single", "credit_minus_debit"]


@dataclass(frozen=True)
class ImportProfile:
    name: str
    source: TransactionSource
    date_columns: tuple[str, ...]
    amount_columns: tuple[str, ...] = ()
    currency_columns: tuple[str, ...] = ()
    reference_columns: tuple[str, ...] = ()
    description_columns: tuple[str, ...] = ()
    debit_columns: tuple[str, ...] = ()
    credit_columns: tuple[str, ...] = ()
    balance_columns: tuple[str, ...] = ()
    account_columns: tuple[str, ...] = ()
    document_number_columns: tuple[str, ...] = ()
    amount_strategy: AmountStrategy = "single"
    infer_currency_from_path: bool = False


LEDGER_PROFILE = ImportProfile(
    name="ledger_default",
    source=TransactionSource.LEDGER,
    date_columns=("JRNLDATE", "DATE"),
    amount_columns=("SCURNAMT", "TRANSAMT"),
    currency_columns=("SCURNCODE", "SRCECURN"),
    reference_columns=("JNLDTLREF",),
    description_columns=("JNLDTLDESC",),
    account_columns=("ACCTID",),
    document_number_columns=("BATCHNBR", "ENTRYNBR", "TRANSNBR"),
)


BANK_PROFILE = ImportProfile(
    name="bank_default",
    source=TransactionSource.BANK,
    date_columns=("Transaction Date", "Value Date"),
    currency_columns=(),
    reference_columns=("Transaction Reference",),
    description_columns=("Description / Narration",),
    debit_columns=("Withdrawal",),
    credit_columns=("Deposit",),
    balance_columns=("Balance",),
    amount_strategy="credit_minus_debit",
    infer_currency_from_path=True,
)


BROWN_GREEN_PROFILE = ImportProfile(
    name="brown_green",
    source=TransactionSource.LEDGER,
    date_columns=("DATE",),
    amount_columns=("SCURNAMT",),
    currency_columns=("SCURNCODE",),
    reference_columns=("JNLDTLREF",),
    description_columns=("JNLDTLDESC",),
    account_columns=("ACCTID",),
)


BROWN_BROWN_PROFILE = ImportProfile(
    name="brown_brown",
    source=TransactionSource.LEDGER,
    date_columns=("JRNLDATE",),
    amount_columns=("SCURNAMT.1",),
    currency_columns=("SCURNCODE.1",),
    reference_columns=("JNLDTLREF.1",),
    description_columns=("JNLDTLDESC.1",),
    account_columns=("ACCTID.1",),
)
