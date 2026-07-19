from dataclasses import dataclass


@dataclass
class Candidate:

    ledger_index: int

    bank_index: int

    score: float

    import pandas as pd

from .candidate_generator import Candidate


class CandidateGenerator:

    def generate(
        self,
        ledger: pd.DataFrame,
        bank: pd.DataFrame,
        ledger_amount_col: str,
        bank_amount_col: str,
    ):

        candidates = []

        for l_idx, l_row in ledger.iterrows():

            amount1 = l_row[ledger_amount_col]

            for b_idx, b_row in bank.iterrows():

                amount2 = b_row[bank_amount_col]

                if amount1 == amount2:

                    candidates.append(
                        Candidate(
                            ledger_index=l_idx,
                            bank_index=b_idx,
                            score=100,
                        )
                    )

        return candidates