import re
import pandas as pd


class Normalizer:

    @staticmethod
    def clean_text(value):
        if pd.isna(value):
            return ""

        value = str(value).upper().strip()

        value = re.sub(r"\s+", " ", value)
        value = re.sub(r"[^A-Z0-9 ]", "", value)

        return value

    @staticmethod
    def clean_reference(value):
        if pd.isna(value):
            return ""

        value = str(value).upper()

        value = re.sub(r"[^A-Z0-9]", "", value)

        return value

    @staticmethod
    def clean_amount(value):
        return round(float(value), 2)

    def normalize(self, df: pd.DataFrame):

        df = df.copy()

        df.columns = [
            c.strip().upper().replace(" ", "_")
            for c in df.columns
        ]

        for col in df.columns:

            if "AMOUNT" in col:
                df[col] = df[col].fillna(0).apply(self.clean_amount)

            elif any(
                key in col
                for key in [
                    "DESCRIPTION",
                    "NARRATION",
                    "DETAILS",
                    "PARTICULARS",
                ]
            ):
                df[col] = df[col].apply(self.clean_text)

            elif any(
                key in col
                for key in [
                    "REFERENCE",
                    "REF",
                    "DOC",
                    "DOCUMENT",
                    "CHEQUE",
                    "CHECK",
                ]
            ):
                df[col] = df[col].apply(self.clean_reference)

        return df