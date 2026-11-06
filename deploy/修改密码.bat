@echo off
cd /d "%~dp0"
set LEDGER_DEBUG=0
set LEDGER_DATA_DIR=%~dp0data
set /p USERNAME_TO_CHANGE=请输入要修改密码的用户名：
"%~dp0python\python.exe" "%~dp0app\manage.py" changepassword %USERNAME_TO_CHANGE%
pause
