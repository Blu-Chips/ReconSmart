# Excel Workpaper Design Sign-off

**Branch:** `develop` (work in progress; `main` remains the initial commit only)  
**Status:** Implemented in `backend/app/engine/reporting/excel_report.py`

## Earlier recommendations vs code

| Recommendation | Prior state | Current |
|----------------|-------------|---------|
| Gutter colour slate-teal `#4F7F84` | Test expected it; code used bright `#00B0F0` with left/right borders only | **Implemented** — `#4F7F84` fill |
| Gutter **inside** borders visible | Missing top/bottom borders → grid lines disappeared | **Implemented** — full 4-side border `#2F4F52` |
| Soften unmatched / exception brown | `#FCE4D6` too strong | **Implemented** — four tints lighter: `#FEF8F5` |
| No text wrapping (uniform rows / Outlook) | `text_wrap: True` on headers and body | **Implemented** — `text_wrap: False` everywhere; fixed row heights |
| Ledger ref/desc → bank description scoring | Exact ref/desc only | **Implemented** — `text_evidence.py` + candidate weights |

## Palette (locked — light cyan)

| Token | Hex |
|-------|-----|
| Header fill | `#9DDEF5` |
| Header border | `#6BB8D4` |
| Gutter fill | `#B5E8F8` |
| Gutter border | `#7EC8E0` |
| Order-conflict wash | `#E8F6FC` |
| Exception / unmatched | `#FEF8F5` |
| Review / variance tint | `#FFF9E8` |
| Zero variance | `#E2F0D9` |
| Cell border | `#D9D9D9` |

## Optional engine modules (UI-ready)

| Feature flag | Module | Default |
|--------------|--------|---------|
| `features.enable_cross_field_text` | Ledger ref/desc ↔ bank description | on |
| `features.enable_order_conflict_match` | Keep crossing pairs matched, lower score | on |
| `features.enable_residual_soft_match` | Soft residual: ≥2 words, ≤7d, ≤5.00 | on |

Configured via `ReconciliationConfig` / `to_audit_dict()` for future UI panels.

## How to run (easiest)

Double-click **`run_recon.bat`** in the repo root.

- Auto-detects `input\*ledger*.xlsx` and `input\*bank*.xlsx`
- Uses `uv run python` when available, else `.venv`, else system Python
- Writes report + audit to `output\`
