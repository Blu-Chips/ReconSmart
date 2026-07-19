from dataclasses import dataclass
from collections.abc import Hashable
from decimal import Decimal
from typing import Optional


@dataclass
class MatchResult:
    ledger_index: Optional[Hashable]
    bank_index: Optional[Hashable]

    score: float

    status: str

    variance: Decimal

    reason: str = ""
