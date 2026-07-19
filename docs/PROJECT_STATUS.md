# ReconSmart Project Status

## Current Sprint

Sprint 1 - Project Foundation and Import Bootstrap

## Status Board

| Task | Title | Status | Approval |
| --- | --- | --- | --- |
| RS-001 | Repository structure | Complete | Prior conversation |
| RS-002 | Initialize Git and develop branch | Complete | Prior conversation |
| RS-003 | Initialize uv project | Complete | Prior conversation |
| RS-004 | Production pyproject.toml | Complete | Verified locally |
| RS-005 | Project configuration and CI hardening | Complete | Verified locally |
| RS-101 | Transaction model | Review | Pending James |
| RS-201 | Excel reader | Review | Pending James |
| RS-202 | Typed transaction importer | Review | Pending James |
| RS-203 | Import profiles and normalization | Review | Pending James |
| RS-301 | Deterministic candidate generation | Review | Pending James |

## Foundation Acceptance Check

| Criterion | Result |
| --- | --- |
| `uv sync` completes | Pass |
| `uv lock` completes | Pass |
| `uv run python backend/app/main.py` runs | Pass |
| `uv run pytest` passes | Pass - 12 tests |
| `uv run ruff check .` passes | Pass |
| `uv run mypy backend tests` passes | Pass |
| Dependency conflicts | None observed |
| App reads sample ledger workbook | Pass - 927 rows, 42 columns |
| App reads sample bank workbook | Pass - 1028 rows, 7 columns |
| App maps ledger workbook into typed transactions | Pass - 927 transactions |
| App maps bank workbook into typed transactions | Pass - 1028 transactions |
| App imports Brown expected workbook with profiles | Pass - 756 Green-side transactions, 732 Brown-side transactions |
| Deterministic candidates generate from typed transactions | Pass - normalized reference/date-window matching with auditable reasons |

## Current Notes

- `pyproject.toml` now includes `pandas-stubs` in the dev dependency group so strict type checking covers the pandas-backed importer and matcher modules.
- Strict typing blockers were resolved in the importer-adjacent engine modules, including package imports, transaction date scoring, DataFrame index typing, and normalizer annotations.
- `TransactionImporter` now supports profile-driven mapping so ledger, bank, and Brown workbook layouts can be imported without changing the importer core.
- Imported `Transaction` records now include normalized reference and description fields alongside source file, worksheet, row number, profile, and raw-row provenance in `original_data`.
- Brown workbook verification shows the expected report contains non-transaction summary or unmatched layout rows; transaction-bearing rows import as 756 Green-side entries and 732 Brown-side entries based on populated date columns.
- `CandidateGenerator` now emits deterministic, explainable candidates from typed transactions using exact amount plus normalized reference and date-window evidence.
- `ExactMatcher` now consumes typed transactions and selects the best unique bank candidate per ledger row using deterministic ordering.
- Focused tests now cover the immutable `Transaction` model, workbook ingestion, normalization behavior, typed transaction mapping, and deterministic candidate generation against sample and Brown-derived fixtures.
- Python cache files are still present in the worktree from prior local execution and should not be committed.

## Next Task

Proceed into exact-match reconciliation stabilization without starting fuzzy or sequence reconciliation yet:

- Integrate deterministic candidates with a reviewable exact-match report over the imported ledger and bank workbooks.
- Add fixture-driven tests that validate matched versus unmatched outputs on representative Brown-style cases.
- Harden tie-breaking and duplicate handling rules so exact-match output is stable and auditable.
- Keep fuzzy logic and sequence alignment out of scope until exact-match reconciliation outputs are stable.
