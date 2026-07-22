from collections.abc import Hashable, Sequence
from decimal import Decimal

from backend.app.engine.config import ScoringWeights

from .candidate_generator import Candidate, CandidateGenerator
from .match import MatchResult
from ..models.transaction import Transaction


class ExactMatcher:
    def __init__(self, candidate_generator: CandidateGenerator | None = None) -> None:
        self.candidate_generator = candidate_generator or CandidateGenerator()

    def match(
        self,
        ledger_transactions: Sequence[Transaction],
        bank_transactions: Sequence[Transaction],
        max_date_delta_days: int = 2,
        weights: ScoringWeights | None = None,
    ) -> list[MatchResult]:
        candidates = self.candidate_generator.generate(
            ledger_transactions=ledger_transactions,
            bank_transactions=bank_transactions,
            max_date_delta_days=max_date_delta_days,
            weights=weights,
        )
        candidate_by_ledger = self._select_best_candidates(candidates)
        results: list[MatchResult] = []

        for ledger_transaction in ledger_transactions:
            candidate = candidate_by_ledger.get(ledger_transaction.row_number)

            if candidate is None:
                results.append(
                    MatchResult(
                        ledger_index=ledger_transaction.row_number,
                        bank_index=None,
                        score=0,
                        variance=ledger_transaction.amount,
                        status="UNMATCHED",
                        reason="No exact candidate within normalized reference/date rules",
                    )
                )
                continue

            results.append(
                MatchResult(
                    ledger_index=candidate.ledger_row_number,
                    bank_index=candidate.bank_row_number,
                    score=candidate.score,
                    variance=Decimal("0"),
                    status="MATCHED",
                    reason=", ".join(candidate.reasons),
                )
            )

        return results

    def _select_best_candidates(
        self,
        candidates: Sequence[Candidate],
    ) -> dict[Hashable, Candidate]:
        chosen: dict[Hashable, Candidate] = {}
        used_bank_rows: set[Hashable] = set()

        for candidate in sorted(
            candidates,
            key=lambda item: (
                -item.score,
                item.date_delta_days,
                item.ledger_row_number,
                item.bank_row_number,
            ),
        ):
            if candidate.ledger_row_number in chosen:
                continue
            if candidate.bank_row_number in used_bank_rows:
                continue

            chosen[candidate.ledger_row_number] = candidate
            used_bank_rows.add(candidate.bank_row_number)

        return chosen
