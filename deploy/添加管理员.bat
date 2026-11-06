@echo off
cd /d "%~dp0"
set LEDGER_DEBUG=0
set LEDGER_DATA_DIR=%~dp0data
"%~dp0python\python.exe" "%~dp0app\manage.py" createsuperuser --email ""
pause
