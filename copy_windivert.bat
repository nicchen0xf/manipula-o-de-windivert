@echo off
echo ========================================
echo WinDivert File Copy Helper
echo ========================================
echo.
echo This will help you copy WinDivert files to the correct location.
echo.
echo Please make sure you have WinDivert.dll and WinDivert64.sys files ready.
echo.
pause

echo.
echo Copying WinDivert files...
echo.

REM Try to copy from common locations
if exist "WinDivert.dll" (
    echo Found WinDivert.dll in current directory
) else (
    echo WinDivert.dll not found in current directory
    echo Please copy WinDivert.dll to this folder
)

if exist "WinDivert64.sys" (
    echo Found WinDivert64.sys in current directory
) else (
    echo WinDivert64.sys not found in current directory
    echo Please copy WinDivert64.sys to this folder
)

echo.
echo Current directory contents:
dir /b *.dll *.sys 2>nul
echo.

if exist "WinDivert.dll" if exist "WinDivert64.sys" (
    echo ✓ All WinDivert files are present!
    echo.
    echo You can now run: python Fake_Lag.py
    echo.
    echo IMPORTANT: Run PowerShell as Administrator first!
) else (
    echo ⚠ Missing WinDivert files!
    echo.
    echo Please copy these files to this directory:
    echo - WinDivert.dll
    echo - WinDivert64.sys
    echo.
    echo Then run this batch file again.
)

pause 