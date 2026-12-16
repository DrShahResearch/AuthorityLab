@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 launcher.py
) else (
    python launcher.py
)
if errorlevel 1 (
    echo.
    echo Could not start AuthorityLab. Install Python 3.10+ and add it to PATH.
    echo You can also run: python launcher.py
    pause
)
