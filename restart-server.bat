@echo off
echo Stopping any running Debt Monitor servers...
taskkill /F /IM pythonw.exe 2>nul
taskkill /F /IM python.exe 2>nul

echo.
echo Clearing cache...
cd /d "C:\Users\lecam\Documents\kimi\workspace\debt-tracker"
rmdir /s /q __pycache__ 2>nul

echo.
echo Starting fresh server...
start pyw app.py

echo.
echo Waiting 3 seconds...
timeout /t 3 /nobreak >nul

echo.
curl -s http://127.0.0.1:5000/api/summary >nul
if %errorlevel% == 0 (
    echo Server is running! Open http://127.0.0.1:5000 in your browser.
) else (
    echo Server may not have started. Try again.
)

pause
