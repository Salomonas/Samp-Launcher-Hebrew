@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo   Building SAMP_Launcher.exe (PyInstaller)
echo ============================================

py -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    py -m pip install pyinstaller
)

echo.
echo Compiling launcher.py with pictures and icon...
py -m PyInstaller --noconfirm --onefile --windowed --name "SAMP_Launcher" --icon "pictures\app_icon.ico" --version-file "version_info.txt" --add-data "pictures;pictures" --add-data "certs;certs" --hidden-import PIL._tkinter_finder launcher.py

echo.
if exist "dist\SAMP_Launcher.exe" (
    echo Build succeeded! File: dist\SAMP_Launcher.exe
) else (
    echo Build failed. Check the output above.
)
pause
