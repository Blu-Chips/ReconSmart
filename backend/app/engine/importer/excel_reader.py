from pathlib import Path

import pandas as pd


class ExcelReader:
    """Reads Excel workbooks into pandas DataFrames."""

    def read(self, path: Path) -> pd.DataFrame:
        return pd.read_excel(path, engine="openpyxl")