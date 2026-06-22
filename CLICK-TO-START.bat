     @echo off
chcp 65001 >nul
title Debt Monitor - Restarting...

echo ==========================================
echo  DEBT MONITOR - Fresh Start
echo ==========================================
echo.

cd /d "C:\Users\lecam\Documents\kimi\workspace\debt-tracker"

echo [1/5] Stopping old servers...
taskkill /F /IM pythonw.exe 2>nul
taskkill /F /IM python.exe 2>nul
echo      Done.

echo [2/5] Clearing cache...
rmdir /s /q __pycache__ 2>nul
rmdir /s /q schedules 2>nul
echo      Done.

echo [3/5] Deleting old database...
del /f debt_tracker.db 2>nul
del /f test_upload.db 2>nul  
echo      Done.

echo [4/5] Starting fresh server...
start "" pyw app.py
echo      Server started in background.

echo [5/5] Waiting for server to be ready...
timeout /t 4 /nobreak >nul

curl -s http://127.0.0.1:5000/api/summary >nul
if %errorlevel% == 0 (
    echo      Server is READY!
    echo.
    echo ==========================================
    echo  OPENING BROWSER...
    echo  URL: http://127.0.0.1:5000
    echo ==========================================
    start http://127.0.0.1:5000
) else (
    echo      Server may need more time.
    echo      Try refreshing the browser in a few seconds.
)

echo.
echo Press any key to close this window...
pause >nul
