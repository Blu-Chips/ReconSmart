from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.engine.importer.transaction_importer import TransactionImporter


def main() -> None:
    ledger = Path("sample_data/ledger")
    bank = Path("sample_data/bank")

    importer = TransactionImporter()

    print("ReconSmart")
    print("-" * 40)

    if ledger.exists():
        for file in ledger.glob("*.xlsx"):
            workbook = importer.import_ledger(file)
            print(f"Ledger : {file.name}")
            print(f"Sheet  : {workbook.worksheet_name}")
            print(f"Rows   : {workbook.row_count}")
            print(f"Cols   : {workbook.column_count}")
            print(f"Txns   : {len(workbook.transactions)}")

    if bank.exists():
        for file in bank.glob("*.xlsx"):
            workbook = importer.import_bank(file)
            print(f"Bank   : {file.name}")
            print(f"Sheet  : {workbook.worksheet_name}")
            print(f"Rows   : {workbook.row_count}")
            print(f"Cols   : {workbook.column_count}")
            print(f"Txns   : {len(workbook.transactions)}")


if __name__ == "__main__":
    main()
