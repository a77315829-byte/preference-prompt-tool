@echo off
setlocal
cd /d "%~dp0..\..\.."
if not exist "scripts\classroom_demo.py" (
 echo Please run this launcher in the original project outputs folder.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" scripts\classroom_demo.py
if errorlevel 1 pause
