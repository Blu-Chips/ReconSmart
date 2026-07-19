from pathlib import Path

from backend.app.engine.importer.excel_reader import ExcelReader


def main() -> None:
    ledger = Path("sample_data/ledger")
    bank = Path("sample_data/bank")

    reader = ExcelReader()

    print("ReconSmart")
    print("-" * 40)

    if ledger.exists():
        for file in ledger.glob("*.xlsx"):
            df = reader.read(file)
            print(f"Ledger : {file.name}")
            print(f"Rows   : {len(df)}")
            print(f"Cols   : {len(df.columns)}")

    if bank.exists():
        for file in bank.glob("*.xlsx"):
            df = reader.read(file)
            print(f"Bank   : {file.name}")
            print(f"Rows   : {len(df)}")
            print(f"Cols   : {len(df.columns)}")


if __name__ == "__main__":
    main()