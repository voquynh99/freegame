@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -m gameradar %*
) else (
    py -3 -m gameradar %*
)
set code=%errorlevel%
if not "%code%"=="0" echo GameRadar exit code: %code%
pause
exit /b %code%
