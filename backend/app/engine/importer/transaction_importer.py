from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from backend.app.engine.importer.excel_reader import ExcelReader
from backend.app.engine.importer.profiles import BANK_PROFILE, LEDGER_PROFILE, ImportProfile
from backend.app.engine.models.transaction import Transaction, TransactionSource
from backend.app.engine.normalizer.normalizer import Normalizer


@dataclass(frozen=True)
class ImportedWorkbook:
    profile_name: str
    source: TransactionSource
    source_file: Path
    worksheet_name: str
    row_count: int
    column_count: int
    transactions: list[Transaction]


class TransactionImporter:
    def __init__(
        self,
        reader: ExcelReader | None = None,
        normalizer: Normalizer | None = None,
    ) -> None:
        self.reader = reader or ExcelReader()
        self.normalizer = normalizer or Normalizer()

    def import_ledger(self, path: Path, sheet_name: str | int = 0) -> ImportedWorkbook:
        return self.import_with_profile(path, LEDGER_PROFILE, sheet_name)

    def import_bank(self, path: Path, sheet_name: str | int = 0) -> ImportedWorkbook:
        return self.import_with_profile(path, BANK_PROFILE, sheet_name)

    def import_with_profile(
        self,
        path: Path,
        profile: ImportProfile,
        sheet_name: str | int = 0,
    ) -> ImportedWorkbook:
        return self._import_workbook(path, profile, sheet_name)

    def _import_workbook(
        self,
        path: Path,
        profile: ImportProfile,
        sheet_name: str | int,
    ) -> ImportedWorkbook:
        worksheet_name = self._resolve_worksheet_name(path, sheet_name)
        dataframe = self.reader.read(path, sheet_name=sheet_name)
        transactions: list[Transaction] = []

        for row_number, (frame_index, row) in enumerate(dataframe.iterrows(), start=2):
            transaction = self._map_row(
                path=path,
                worksheet_name=worksheet_name,
                profile=profile,
                row_number=row_number,
                frame_index=frame_index,
                row=row,
            )

            if transaction is not None:
                transactions.append(transaction)

        return ImportedWorkbook(
            profile_name=profile.name,
            source=profile.source,
            source_file=path,
            worksheet_name=worksheet_name,
            row_count=len(dataframe),
            column_count=len(dataframe.columns),
            transactions=transactions,
        )

    def _resolve_worksheet_name(self, path: Path, sheet_name: str | int) -> str:
        if isinstance(sheet_name, str):
            return sheet_name

        worksheet_names = self.reader.sheet_names(path)
        return worksheet_names[sheet_name]

    def _map_row(
        self,
        path: Path,
        worksheet_name: str,
        profile: ImportProfile,
        row_number: int,
        frame_index: Any,
        row: pd.Series[Any],
    ) -> Transaction | None:
        transaction_date = self._extract_date(row, profile.date_columns)
        amount = self._extract_amount(row, profile)

        if transaction_date is None or amount is None:
            return None

        currency = self._extract_string(row, profile.currency_columns)
        if currency is None and profile.infer_currency_from_path:
            currency = self._infer_currency(path)

        reference = self._extract_string(row, profile.reference_columns)
        description = self._extract_string(row, profile.description_columns)
        debit, credit = self._extract_debit_credit(row, profile, amount)

        return Transaction(
            row_number=row_number,
            source=profile.source,
            transaction_date=transaction_date,
            amount=amount,
            currency=currency or "UNKNOWN",
            reference=reference,
            description=description,
            normalized_reference=self._normalize_reference(reference),
            normalized_description=self._normalize_description(description),
            debit=debit,
            credit=credit,
            balance=self._extract_decimal(row, profile.balance_columns),
            account=self._extract_string(row, profile.account_columns),
            document_number=self._compose_document_number(row, profile),
            original_data=self._build_original_data(
                path=path,
                worksheet_name=worksheet_name,
                profile=profile,
                row_number=row_number,
                frame_index=frame_index,
                row=row,
            ),
        )

    def _compose_document_number(
        self,
        row: pd.Series[Any],
        profile: ImportProfile,
    ) -> str | None:
        if not profile.document_number_columns:
            return self._extract_string(row, profile.reference_columns)

        parts = [self._optional_string(row.get(column)) for column in profile.document_number_columns]
        present_parts = [part for part in parts if part]
        return "-".join(present_parts) if present_parts else None

    def _build_original_data(
        self,
        path: Path,
        worksheet_name: str,
        profile: ImportProfile,
        row_number: int,
        frame_index: Any,
        row: pd.Series[Any],
    ) -> dict[str, object]:
        raw_row = {
            str(column): self._serialize_value(row[column])
            for column in row.index
        }

        return {
            "profile": profile.name,
            "source_file": path.name,
            "source_path": str(path),
            "worksheet": worksheet_name,
            "source_row_number": row_number,
            "dataframe_index": self._serialize_value(frame_index),
            "raw": raw_row,
        }

    def _extract_date(
        self,
        row: pd.Series[Any],
        candidate_columns: tuple[str, ...],
    ) -> date | None:
        for column in candidate_columns:
            if column not in row.index:
                continue

            value = row.get(column)
            if pd.isna(value):
                continue

            if isinstance(value, datetime):
                return value.date()

            if isinstance(value, date):
                return value

            text = self._optional_string(value)
            if text is None:
                continue

            for pattern in ("%Y%m%d", "%d-%b-%Y", "%Y-%m-%d"):
                try:
                    return datetime.strptime(text, pattern).date()
                except ValueError:
                    continue

            parsed = pd.to_datetime(text, errors="coerce")
            if not pd.isna(parsed):
                if isinstance(parsed, pd.Timestamp):
                    return parsed.date()

        return None

    def _extract_amount(
        self,
        row: pd.Series[Any],
        profile: ImportProfile,
    ) -> Decimal | None:
        if profile.amount_strategy == "credit_minus_debit":
            debit = self._extract_decimal(row, profile.debit_columns)
            credit = self._extract_decimal(row, profile.credit_columns)

            if debit is None and credit is None:
                return None

            return (credit or Decimal("0")) - (debit or Decimal("0"))

        return self._extract_decimal(row, profile.amount_columns)

    def _extract_debit_credit(
        self,
        row: pd.Series[Any],
        profile: ImportProfile,
        amount: Decimal,
    ) -> tuple[Decimal | None, Decimal | None]:
        if profile.amount_strategy == "credit_minus_debit":
            return (
                self._extract_decimal(row, profile.debit_columns),
                self._extract_decimal(row, profile.credit_columns),
            )

        debit = abs(amount) if amount < 0 else None
        credit = amount if amount > 0 else None
        return debit, credit

    def _extract_decimal(
        self,
        row: pd.Series[Any],
        candidate_columns: tuple[str, ...],
    ) -> Decimal | None:
        for column in candidate_columns:
            if column not in row.index:
                continue
            value = self._optional_decimal(row.get(column))
            if value is not None:
                return value

        return None

    def _extract_string(
        self,
        row: pd.Series[Any],
        candidate_columns: tuple[str, ...],
    ) -> str | None:
        for column in candidate_columns:
            if column not in row.index:
                continue
            value = self._optional_string(row.get(column))
            if value is not None:
                return value

        return None

    def _normalize_reference(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = self.normalizer.clean_reference(value)
        return normalized or None

    def _normalize_description(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = self.normalizer.clean_text(value)
        return normalized or None

    def _infer_currency(self, path: Path) -> str:
        prefix = path.stem.split("_", maxsplit=1)[0].strip().upper()
        if re.fullmatch(r"[A-Z]{3}", prefix):
            return prefix
        return "UNKNOWN"

    def _optional_decimal(self, value: Any) -> Decimal | None:
        text = self._optional_string(value)
        if text is None:
            return None
        return Decimal(text.replace(",", ""))

    def _coalesce_optional_string(self, *values: Any) -> str | None:
        for value in values:
            text = self._optional_string(value)
            if text is not None:
                return text
        return None

    def _optional_string(self, value: Any) -> str | None:
        if pd.isna(value):
            return None

        if hasattr(value, "item") and not isinstance(value, (str, bytes)):
            try:
                return self._optional_string(value.item())
            except ValueError:
                pass

        if isinstance(value, float) and value.is_integer():
            return str(int(value))

        text = str(value).strip()
        if not text or text.lower() == "nan":
            return None

        return text

    def _serialize_value(self, value: Any) -> object:
        if pd.isna(value):
            return None

        if hasattr(value, "item") and not isinstance(value, (str, bytes)):
            try:
                return self._serialize_value(value.item())
            except ValueError:
                pass

        if isinstance(value, datetime):
            return value.isoformat()

        if isinstance(value, date):
            return value.isoformat()

        if isinstance(value, (str, bool, int, float)):
            return value

        return str(value)
