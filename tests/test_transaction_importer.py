from datetime import date
from decimal import Decimal
from pathlib import Path

from backend.app.engine.importer.profiles import BROWN_BROWN_PROFILE, BROWN_GREEN_PROFILE
from backend.app.engine.importer.transaction_importer import TransactionImporter
from backend.app.engine.models.transaction import TransactionSource


ROOT = Path(__file__).resolve().parents[1]


def test_transaction_importer_maps_sample_ledger_workbook() -> None:
    importer = TransactionImporter()
    path = ROOT / "sample_data" / "ledger" / "USD_LEDGER I&M_Jan 2026.xlsx"

    workbook = importer.import_ledger(path)
    first_transaction = workbook.transactions[0]

    assert workbook.profile_name == "ledger_default"
    assert workbook.source is TransactionSource.LEDGER
    assert workbook.worksheet_name == "sheet1"
    assert workbook.row_count == 927
    assert workbook.column_count == 42
    assert len(workbook.transactions) == 927
    assert first_transaction.row_number == 2
    assert first_transaction.transaction_date == date(2026, 1, 1)
    assert first_transaction.amount == Decimal("31408.35")
    assert first_transaction.currency == "USD"
    assert first_transaction.reference == "2213894664188"
    assert first_transaction.normalized_reference == "2213894664188"
    assert first_transaction.normalized_description == "CANCELLATION PAYMENT REFERENCE 221389466418"
    assert first_transaction.account == "200029000019"
    assert first_transaction.document_number == "22-1320-40"
    assert first_transaction.original_data["profile"] == "ledger_default"
    assert first_transaction.original_data["source_file"] == path.name
    assert first_transaction.original_data["worksheet"] == "sheet1"
    assert first_transaction.original_data["source_row_number"] == 2


def test_transaction_importer_maps_sample_bank_workbook() -> None:
    importer = TransactionImporter()
    path = ROOT / "sample_data" / "bank" / "USD_BANK TRN I&M_Jan 2026_v2.xlsx"

    workbook = importer.import_bank(path)
    first_transaction = workbook.transactions[0]

    assert workbook.profile_name == "bank_default"
    assert workbook.source is TransactionSource.BANK
    assert workbook.worksheet_name == "Sheet1"
    assert workbook.row_count == 1028
    assert workbook.column_count == 7
    assert len(workbook.transactions) == 1028
    assert first_transaction.row_number == 2
    assert first_transaction.transaction_date == date(2026, 1, 1)
    assert first_transaction.amount == Decimal("-246298.84")
    assert first_transaction.currency == "USD"
    assert first_transaction.reference == "S43425893"
    assert first_transaction.normalized_reference == "S43425893"
    assert first_transaction.normalized_description == "LOAN RECOVERY FOR0020085157401504"
    assert first_transaction.debit == Decimal("246298.84")
    assert first_transaction.credit is None
    assert first_transaction.balance == Decimal("731613.68")
    assert first_transaction.original_data["profile"] == "bank_default"
    assert first_transaction.original_data["source_file"] == path.name
    assert first_transaction.original_data["worksheet"] == "Sheet1"
    assert first_transaction.original_data["source_row_number"] == 2


def test_transaction_importer_imports_brown_expected_workbook_with_profiles() -> None:
    importer = TransactionImporter()
    path = ROOT / "sample_data" / "expected" / "SAGE300_BROWN_I&M USD_DEC 2025.xlsx"

    green = importer.import_with_profile(path, BROWN_GREEN_PROFILE)
    brown = importer.import_with_profile(path, BROWN_BROWN_PROFILE)

    assert green.profile_name == "brown_green"
    assert brown.profile_name == "brown_brown"
    assert len(green.transactions) == 756
    assert len(brown.transactions) == 732
    assert green.transactions[0].transaction_date == date(2025, 12, 1)
    assert brown.transactions[0].transaction_date == date(2025, 12, 1)
    assert green.transactions[0].amount == Decimal("6549.2")
    assert brown.transactions[0].amount == Decimal("6549.2")
    assert green.transactions[0].normalized_reference == "RCT0008716"
    assert brown.transactions[0].normalized_reference == "1143004"
