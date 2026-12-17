@echo off
setlocal
cd /d "%~dp0..\..\.."
if not exist "scripts\classroom_demo.py" (
 echo Please run this launcher in the original project outputs folder.
 pause
 exit /b 1
)
echo Use a trusted Wi-Fi or private hotspot. Demo accounts only.
echo Press Ctrl+C to stop the server.
".venv\Scripts\python.exe" scripts\classroom_demo.py --host auto
if errorlevel 1 pause
