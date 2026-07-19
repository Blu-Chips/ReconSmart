from pathlib import Path

from backend.app.engine.importer.excel_reader import ExcelReader


ROOT = Path(__file__).resolve().parents[1]


def test_excel_reader_reads_sample_ledger_workbook() -> None:
    reader = ExcelReader()
    path = ROOT / "sample_data" / "ledger" / "USD_LEDGER I&M_Jan 2026.xlsx"

    dataframe = reader.read(path)

    assert dataframe.shape == (927, 42)


def test_excel_reader_reads_sample_bank_workbook() -> None:
    reader = ExcelReader()
    path = ROOT / "sample_data" / "bank" / "USD_BANK TRN I&M_Jan 2026_v2.xlsx"

    dataframe = reader.read(path)

    assert dataframe.shape == (1028, 7)
