@echo off
setlocal
cd /d "%~dp0"
if exist "LocalAIStudio.exe" (
    start "" "%~dp0LocalAIStudio.exe" --workspace "%~dp0."
    exit /b
)
if exist "dist\LocalAIStudio\LocalAIStudio.exe" (
    start "" "%~dp0dist\LocalAIStudio\LocalAIStudio.exe" --workspace "%~dp0."
    exit /b
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
    exit /b
)
echo Install Local AI Studio or create the project virtual environment.
pause
