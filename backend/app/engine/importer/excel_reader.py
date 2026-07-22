from pathlib import Path
from typing import final

import pandas as pd


@final
class ExcelReader:
    """Reads Excel workbooks into pandas DataFrames."""

    def read(self, path: Path, sheet_name: str | int = 0) -> pd.DataFrame:
        return pd.read_excel(path, sheet_name=sheet_name, engine="openpyxl")

    def sheet_names(self, path: Path) -> list[str]:
        workbook = pd.ExcelFile(path, engine="openpyxl")
        return [str(name) for name in workbook.sheet_names]
