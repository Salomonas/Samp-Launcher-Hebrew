@echo off
setlocal
cd /d "%~dp0"
echo ======================================================
echo   Building SAMP_Launcher_Setup.exe (--onedir + Inno)
echo ======================================================

py -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    py -m pip install pyinstaller
)

echo.
echo [1/2] Building --onedir bundle...
py -m PyInstaller --noconfirm --onedir --windowed --name "SAMP_Launcher" --icon "pictures\app_icon.ico" --version-file "version_info.txt" --add-data "pictures;pictures" --add-data "certs;certs" --hidden-import PIL._tkinter_finder --distpath dist_onedir --workpath build_onedir launcher.py
if errorlevel 1 (
    echo PyInstaller build failed.
    pause
    exit /b 1
)

set "ISCC_EXE="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC_EXE=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC_EXE=C:\Program Files\Inno Setup 6\ISCC.exe"

if "%ISCC_EXE%"=="" (
    echo ERROR: Inno Setup 6 ISCC.exe not found.
    pause
    exit /b 1
)

echo.
echo [2/2] Compiling Inno Setup installer...
"%ISCC_EXE%" installer.iss
if errorlevel 1 (
    echo Inno Setup failed.
    pause
    exit /b 1
)

echo.
if exist "dist\SAMP_Launcher_Setup.exe" (
    echo Build succeeded! File: dist\SAMP_Launcher_Setup.exe
) else (
    echo Build failed.
)
pause
