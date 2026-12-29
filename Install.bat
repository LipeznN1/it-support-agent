@echo off
title Install IT Support Agent
cd /d "%~dp0"

python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 || (
    echo ERROR: Python 3.10 or later not found. Install it from https://www.python.org
    echo and select "Add python.exe to PATH".
    pause & exit /b 1
)

:: A .venv copied from another computer does not work: remove and recreate it.
if exist ".venv" (
    ".venv\Scripts\python.exe" -c "import openpyxl, pymysql" >nul 2>&1 || rmdir /s /q ".venv"
)
if not exist ".venv\Scripts\python.exe" (
    echo Creating the Python environment...
    python -m venv ".venv" || (pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (pause & exit /b 1)
)

if not exist "config.ini" copy "config.example.ini" "config.ini" >nul

where ollama >nul 2>&1 || (
    echo ERROR: Ollama not found. Install it from https://ollama.com and run this file again.
    pause & exit /b 1
)
for /f %%M in ('".venv\Scripts\python.exe" -c "from config import CFG; print(CFG.get('ai', 'model'))"') do set "MODEL=%%M"
echo Checking the model %MODEL% (the first download takes a few GB)...
ollama pull %MODEL% || (
    echo ERROR: could not download the model. Check the internet connection and run this file again.
    pause & exit /b 1
)

echo.
echo Done. Review config.ini and run Start-Agent.bat.
pause
