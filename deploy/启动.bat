@echo off
title 送餐公司账务系统
cd /d "%~dp0"
set LEDGER_DEBUG=0
set LEDGER_DATA_DIR=%~dp0data
set PY="%~dp0python\python.exe"

echo 正在检查数据库……
%PY% "%~dp0app\manage.py" setup
if errorlevel 1 goto stopped

%PY% "%~dp0app\manage.py" serve

:stopped
echo.
echo 程序已停止。如果上面有错误信息，请拍照或截图发给技术人员。
pause
