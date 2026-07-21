"""Detect sequence-crossing matches and apply a lower-confidence score.

When pair A sorts before pair B on the ledger side but the corresponding bank
rows sort in the opposite order, the workpaper surfaces an *order conflict*.
Those pairs remain matches — with a reduced score and an explicit reason tag.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.engine.config import OrderConflictPolicy
from backend.app.engine.matcher.alignment_matcher import transaction_sort_key
from backend.app.engine.matcher.match import MatchResult
from backend.app.engine.run import MatchedPair


def apply_order_conflict_scores(
    pairs: Sequence[MatchedPair],
    policy: OrderConflictPolicy | None = None,
) -> list[MatchedPair]:
    """Return pairs with order-conflict members scored down and tagged."""
    policy = policy or OrderConflictPolicy()
    if len(pairs) < 2:
        return list(pairs)

    indexed = list(enumerate(pairs))
    # Ledger sequence order among matched pairs.
    by_ledger = sorted(
        indexed,
        key=lambda item: transaction_sort_key(item[1].ledger_transaction),
    )
    conflict_indices: set[int] = set()

    # Inversion: earlier ledger pair has a later bank position than a later ledger pair.
    for i, (idx_a, pair_a) in enumerate(by_ledger):
        bank_key_a = transaction_sort_key(pair_a.bank_transaction)
        for idx_b, pair_b in by_ledger[i + 1 :]:
            bank_key_b = transaction_sort_key(pair_b.bank_transaction)
            if bank_key_a > bank_key_b:
                conflict_indices.add(idx_a)
                conflict_indices.add(idx_b)

    if not conflict_indices:
        return list(pairs)

    updated: list[MatchedPair] = []
    for index, pair in enumerate(pairs):
        if index not in conflict_indices:
            updated.append(pair)
            continue
        new_score = max(policy.score_floor, pair.result.score - policy.score_penalty)
        reason = pair.result.reason or ""
        if "order_conflict" not in reason:
            reason = f"{reason}, order_conflict".lstrip(", ")
        status = "MATCHED" if policy.force_matched else pair.result.status
        updated.append(
            MatchedPair(
                ledger_transaction=pair.ledger_transaction,
                bank_transaction=pair.bank_transaction,
                result=MatchResult(
                    ledger_index=pair.result.ledger_index,
                    bank_index=pair.result.bank_index,
                    score=new_score,
                    variance=pair.result.variance,
                    status=status,
                    reason=reason,
                ),
            )
        )
    return updated


def is_order_conflict_pair(
    pairs: Sequence[MatchedPair],
    ledger_row: int,
    bank_row: int,
) -> bool:
    """Utility for report styling: whether this pair was tagged order_conflict."""
    for pair in pairs:
        if (
            pair.ledger_transaction.row_number == ledger_row
            and pair.bank_transaction.row_number == bank_row
        ):
            return "order_conflict" in (pair.result.reason or "")
    return False
