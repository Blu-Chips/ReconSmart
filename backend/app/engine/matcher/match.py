from dataclasses import dataclass
from typing import Optional


@dataclass
class MatchResult:
    ledger_index: Optional[int]
    bank_index: Optional[int]

    score: float

    status: str

    variance: float

    reason: str = ""