import pandas as pd

from .match import MatchResult


class ExactMatcher:

    def match(
        self,
        ledger: pd.DataFrame,
        bank: pd.DataFrame,
        ledger_amount_col: str,
        bank_amount_col: str,
    ):

        results = []

        used_bank = set()

        for l_idx, l_row in ledger.iterrows():

            amount = l_row[ledger_amount_col]

            found = False

            for b_idx, b_row in bank.iterrows():

                if b_idx in used_bank:
                    continue

                if amount == b_row[bank_amount_col]:

                    used_bank.add(b_idx)

                    results.append(
                        MatchResult(
                            ledger_index=l_idx,
                            bank_index=b_idx,
                            score=100,
                            variance=0,
                            status="MATCHED",
                        )
                    )

                    found = True
                    break

            if not found:

                results.append(
                    MatchResult(
                        ledger_index=l_idx,
                        bank_index=None,
                        score=0,
                        variance=amount,
                        status="UNMATCHED",
                    )
                )

        return results