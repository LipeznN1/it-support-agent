@echo off
title IT Support Agent
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Run Install.bat first.
    pause & exit /b 1
)

curl.exe -s -m 3 -o nul http://127.0.0.1:11434 || (
    echo Starting Ollama...
    start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
    timeout /t 5 /nobreak >nul
)

start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8090"
".venv\Scripts\python.exe" app.py
pause
