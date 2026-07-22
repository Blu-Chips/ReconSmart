"""Immutable audit trail for reconciliation decisions.

Every match, non-match, and run lifecycle event is recorded as an
``AuditEntry`` with a timestamp, run correlation ID, and human-readable
reason.  Entries are append-only; once written they cannot be modified
or deleted.

Persistence is via JSON Lines (one JSON object per line) which is
append-safe, grep-friendly, and trivially parseable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any


class AuditEventType(str, Enum):
    """Categories of auditable events."""

    RUN_START = "RUN_START"
    MATCH = "MATCH"
    REVIEW = "REVIEW"
    UNMATCH_LEDGER = "UNMATCH_LEDGER"
    UNMATCH_BANK = "UNMATCH_BANK"
    RUN_COMPLETE = "RUN_COMPLETE"


@dataclass(frozen=True)
class AuditEntry:
    """A single immutable audit record.

    Attributes:
        timestamp: UTC instant the event was recorded.
        run_id: Correlation ID linking all entries in one reconciliation run.
        event_type: Category of this event.
        ledger_row: Source row number on the ledger side (None for bank-only).
        bank_row: Source row number on the bank side (None for ledger-only).
        score: Match confidence score (0.0 for non-match events).
        status: Outcome label — MATCHED, REVIEW, UNMATCHED, or lifecycle.
        reason: Human-readable explanation of the decision.
        details: Arbitrary metadata (amounts, references, config snapshot…).
    """

    timestamp: str
    run_id: str
    event_type: str
    ledger_row: int | None = None
    bank_row: int | None = None
    score: float = 0.0
    status: str = ""
    reason: str = ""
    details: dict[str, object] = field(default_factory=dict)


class _DecimalEncoder(json.JSONEncoder):
    """Serialise ``Decimal`` values as strings to avoid float precision loss."""

    def default(self, o: object) -> Any:
        if isinstance(o, Decimal):
            return str(o)
        return super().default(o)


class AuditLogger:
    """Append-only audit logger for reconciliation runs.

    Usage::

        logger = AuditLogger()
        logger.log_run_start(run_id, config_snapshot, ledger_meta, bank_meta)
        logger.log_match(run_id, ledger_txn, bank_txn, result)
        logger.log_run_complete(run_id, summary)
        logger.to_jsonl(Path("audit.jsonl"))
    """

    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []

    @property
    def entries(self) -> tuple[AuditEntry, ...]:
        """Return all recorded entries as an immutable tuple."""
        return tuple(self._entries)

    def log_run_start(
        self,
        run_id: str,
        config_snapshot: dict[str, object],
        ledger_meta: dict[str, object],
        bank_meta: dict[str, object],
    ) -> None:
        """Record the beginning of a reconciliation run."""
        self._entries.append(
            AuditEntry(
                timestamp=_utc_now(),
                run_id=run_id,
                event_type=AuditEventType.RUN_START.value,
                status="STARTED",
                reason="Reconciliation run initiated",
                details={
                    "config": config_snapshot,
                    "ledger": ledger_meta,
                    "bank": bank_meta,
                },
            )
        )

    def log_match(
        self,
        run_id: str,
        ledger_row: int,
        bank_row: int,
        score: float,
        status: str,
        reason: str,
        details: dict[str, object] | None = None,
    ) -> None:
        """Record a match or review decision between two transactions."""
        event_type = (
            AuditEventType.MATCH.value
            if status == "MATCHED"
            else AuditEventType.REVIEW.value
        )
        self._entries.append(
            AuditEntry(
                timestamp=_utc_now(),
                run_id=run_id,
                event_type=event_type,
                ledger_row=ledger_row,
                bank_row=bank_row,
                score=score,
                status=status,
                reason=reason,
                details=details or {},
            )
        )

    def log_unmatch_ledger(
        self,
        run_id: str,
        ledger_row: int,
        reason: str,
        details: dict[str, object] | None = None,
    ) -> None:
        """Record a ledger transaction that found no match."""
        self._entries.append(
            AuditEntry(
                timestamp=_utc_now(),
                run_id=run_id,
                event_type=AuditEventType.UNMATCH_LEDGER.value,
                ledger_row=ledger_row,
                score=0.0,
                status="UNMATCHED",
                reason=reason,
                details=details or {},
            )
        )

    def log_unmatch_bank(
        self,
        run_id: str,
        bank_row: int,
        reason: str,
        details: dict[str, object] | None = None,
    ) -> None:
        """Record a bank transaction that found no match."""
        self._entries.append(
            AuditEntry(
                timestamp=_utc_now(),
                run_id=run_id,
                event_type=AuditEventType.UNMATCH_BANK.value,
                bank_row=bank_row,
                score=0.0,
                status="UNMATCHED",
                reason=reason,
                details=details or {},
            )
        )

    def log_run_complete(
        self,
        run_id: str,
        summary: dict[str, object],
    ) -> None:
        """Record the successful completion of a reconciliation run."""
        self._entries.append(
            AuditEntry(
                timestamp=_utc_now(),
                run_id=run_id,
                event_type=AuditEventType.RUN_COMPLETE.value,
                status="COMPLETED",
                reason="Reconciliation run completed",
                details=summary,
            )
        )

    def to_jsonl(self, path: Path) -> Path:
        """Write all entries as JSON Lines.  Creates parent dirs if needed."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for entry in self._entries:
                line = json.dumps(asdict(entry), cls=_DecimalEncoder, ensure_ascii=False)
                fh.write(line + "\n")
        return path

    @staticmethod
    def from_jsonl(path: Path) -> list[AuditEntry]:
        """Read entries back from a JSON Lines file."""
        entries: list[AuditEntry] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                entries.append(AuditEntry(**data))
        return entries


def _utc_now() -> str:
    """ISO 8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()
