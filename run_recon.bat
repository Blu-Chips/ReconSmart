@echo off
setlocal EnableExtensions EnableDelayedExpansion
title ReconSmart
cd /d "%~dp0"

echo.
echo  ============================================================
echo   ReconSmart — Enterprise Reconciliation
echo  ============================================================
echo.

:: Prefer uv (project standard). Fall back to .venv, then system Python.
set "PY_CMD="
where uv >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PY_CMD=uv run python"
    goto :have_python
)
if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
    goto :have_python
)
where python >nul 2>&1
if %ERRORLEVEL%==0 (
    set "PY_CMD=python"
    goto :have_python
)

echo  [ERROR] Python not found. Install uv (https://docs.astral.sh/uv/) or Python 3.13+.
goto :fail

:have_python
if not exist "input\" (
    echo  [ERROR] input\ folder not found next to this script.
    goto :fail
)

:: Auto-detect ledger and bank workbooks in input\ (*ledger* / *bank* preferred).
set "LEDGER_FILE="
set "BANK_FILE="

for %%F in ("input\*ledger*.xlsx") do (
    if not defined LEDGER_FILE set "LEDGER_FILE=%%~fF"
)
for %%F in ("input\*bank*.xlsx") do (
    if not defined BANK_FILE set "BANK_FILE=%%~fF"
)

:: Fallback: any two .xlsx files (first = ledger, second = bank) if names differ.
if not defined LEDGER_FILE (
    for %%F in ("input\*.xlsx") do (
        if not defined LEDGER_FILE (
            set "LEDGER_FILE=%%~fF"
        ) else if not defined BANK_FILE (
            if /I not "%%~fF"=="!LEDGER_FILE!" set "BANK_FILE=%%~fF"
        )
    )
)

if not defined LEDGER_FILE (
    echo  [ERROR] No ledger Excel found in input\
    echo          Name the file with "ledger" in it, e.g. USD_LEDGER_..._ledger.xlsx
    goto :fail
)
if not defined BANK_FILE (
    echo  [ERROR] No bank Excel found in input\
    echo          Name the file with "bank" in it, e.g. USD_BANK_..._bank.xlsx
    goto :fail
)

if not exist "output\" mkdir "output"

echo  Ledger : %LEDGER_FILE%
echo  Bank   : %BANK_FILE%
echo  Output : %CD%\output
echo  Mode   : SCORING  (edit this .bat to use DETERMINISTIC)
echo.
echo  Running reconciliation...
echo.

%PY_CMD% -m backend.app.main reconcile ^
    --ledger "%LEDGER_FILE%" ^
    --bank   "%BANK_FILE%" ^
    --output "output" ^
    --mode SCORING

if errorlevel 1 (
    echo.
    echo  [ERROR] Reconciliation failed. See messages above.
    goto :fail
)

echo.
echo  Done. Open the newest reconciliation_*.xlsx in the output\ folder.
echo.
pause
endlocal
exit /b 0

:fail
echo.
pause
endlocal
exit /b 1
