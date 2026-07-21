"""Tests for the audit trail system."""

import json
import tempfile
from pathlib import Path

from backend.app.engine.audit.audit_logger import AuditEntry, AuditEventType, AuditLogger


def test_audit_logger_records_entries() -> None:
    logger = AuditLogger()
    assert len(logger.entries) == 0

    logger.log_run_start(
        run_id="test-run-001",
        config_snapshot={"threshold": 70.0},
        ledger_meta={"file": "ledger.xlsx", "count": 100},
        bank_meta={"file": "bank.xlsx", "count": 200},
    )
    assert len(logger.entries) == 1
    assert logger.entries[0].event_type == AuditEventType.RUN_START.value
    assert logger.entries[0].run_id == "test-run-001"


def test_audit_logger_match_and_unmatch() -> None:
    logger = AuditLogger()
    logger.log_match(
        run_id="run-002",
        ledger_row=10,
        bank_row=20,
        score=85.0,
        status="MATCHED",
        reason="amount_exact, reference_exact, date_exact",
    )
    logger.log_unmatch_ledger(
        run_id="run-002",
        ledger_row=11,
        reason="No candidate met matching criteria",
    )
    logger.log_unmatch_bank(
        run_id="run-002",
        bank_row=21,
        reason="No ledger candidate claimed this bank transaction",
    )

    entries = logger.entries
    assert len(entries) == 3
    assert entries[0].event_type == AuditEventType.MATCH.value
    assert entries[0].score == 85.0
    assert entries[1].event_type == AuditEventType.UNMATCH_LEDGER.value
    assert entries[1].ledger_row == 11
    assert entries[2].event_type == AuditEventType.UNMATCH_BANK.value
    assert entries[2].bank_row == 21


def test_audit_logger_review_event() -> None:
    logger = AuditLogger()
    logger.log_match(
        run_id="run-003",
        ledger_row=10,
        bank_row=20,
        score=65.0,
        status="REVIEW",
        reason="amount_exact, date_window",
    )
    assert logger.entries[0].event_type == AuditEventType.REVIEW.value
    assert logger.entries[0].status == "REVIEW"


def test_audit_entries_are_immutable() -> None:
    entry = AuditEntry(
        timestamp="2026-01-01T00:00:00Z",
        run_id="test",
        event_type="MATCH",
    )
    try:
        entry.run_id = "changed"  # type: ignore[misc]
        raise AssertionError("Expected FrozenInstanceError")
    except AttributeError:
        pass


def test_jsonl_roundtrip() -> None:
    logger = AuditLogger()
    logger.log_run_start(
        run_id="roundtrip-001",
        config_snapshot={"threshold": 70},
        ledger_meta={"file": "test.xlsx"},
        bank_meta={"file": "test_bank.xlsx"},
    )
    logger.log_match(
        run_id="roundtrip-001",
        ledger_row=5,
        bank_row=10,
        score=100.0,
        status="MATCHED",
        reason="perfect match",
    )
    logger.log_run_complete(
        run_id="roundtrip-001",
        summary={"matched": 1},
    )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "audit.jsonl"
        logger.to_jsonl(path)

        # Verify file is valid JSON Lines
        lines = path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 3
        for line in lines:
            parsed = json.loads(line)
            assert "run_id" in parsed
            assert "event_type" in parsed

        # Verify roundtrip
        restored = AuditLogger.from_jsonl(path)
        assert len(restored) == 3
        assert restored[0].event_type == AuditEventType.RUN_START.value
        assert restored[1].event_type == AuditEventType.MATCH.value
        assert restored[1].ledger_row == 5
        assert restored[2].event_type == AuditEventType.RUN_COMPLETE.value


def test_run_lifecycle_ordering() -> None:
    logger = AuditLogger()
    logger.log_run_start("run-lc", {}, {}, {})
    logger.log_match("run-lc", 1, 1, 80.0, "MATCHED", "test")
    logger.log_unmatch_ledger("run-lc", 2, "no match")
    logger.log_unmatch_bank("run-lc", 3, "no claim")
    logger.log_run_complete("run-lc", {"total": 4})

    types = [e.event_type for e in logger.entries]
    assert types == [
        AuditEventType.RUN_START.value,
        AuditEventType.MATCH.value,
        AuditEventType.UNMATCH_LEDGER.value,
        AuditEventType.UNMATCH_BANK.value,
        AuditEventType.RUN_COMPLETE.value,
    ]
