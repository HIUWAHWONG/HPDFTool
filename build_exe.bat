@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title HPDFTool Build Pipeline

for /f %%A in ('echo prompt $E ^| cmd') do set "ESC=%%A"
set "C_RESET=%ESC%[0m"
set "C_BOLD=%ESC%[1m"
set "C_CYAN=%ESC%[36m"
set "C_GREEN=%ESC%[32m"
set "C_YELLOW=%ESC%[33m"
set "C_RED=%ESC%[31m"
set "C_GRAY=%ESC%[90m"

set "HERE=%~dp0"
set "SRC=%~1"
if "%SRC%"=="" set "SRC=%HERE%HPDFTool.py"

cls
echo.
echo %C_BOLD%%C_CYAN%  HPDFTool Standalone Executable Builder%C_RESET%
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%

if not exist "%SRC%" (
    echo   %C_RED%[FAIL]%C_RESET% Target script not found: "%SRC%"
    goto :err
)

for %%F in ("%SRC%") do (
    set "SRC_NAME=%%~nF"
    set "SRC_DIR=%%~dpF"
)

echo   %C_GRAY%Source :%C_RESET% %SRC%
echo   %C_GRAY%Output :%C_RESET% %HERE%dist\%SRC_NAME%.exe
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%
echo.

set "START_TIME=%TIME%"
set "VENV=%HERE%.venv_build"
set "VPY=%VENV%\Scripts\python.exe"

REM Close any running instance of the target executable to prevent file lock errors
taskkill /F /IM "%SRC_NAME%.exe" >nul 2>&1

REM [1/4] Verify Python installation
echo %C_BOLD%[1/4] Verifying Python Environment%C_RESET%
where python >nul 2>&1
if errorlevel 1 (
    echo   %C_RED%[FAIL]%C_RESET% Python not found in PATH. Install Python 3.9+ first.
    goto :err
)
for /f "tokens=*" %%V in ('python --version 2^>^&1') do set "PY_VER=%%V"
echo   %C_GREEN%[OK]%C_RESET%   Detected !PY_VER!
echo.

REM [2/4] Create or reuse isolated virtual environment
echo %C_BOLD%[2/4] Preparing Build Virtual Environment%C_RESET%
if not exist "%VPY%" (
    echo   %C_GRAY%[INFO]%C_RESET% Creating isolated venv at .venv_build ...
    python -m venv "%VENV%"
    if errorlevel 1 goto :err
    echo   %C_GREEN%[OK]%C_RESET%   Virtual environment created.
) else (
    echo   %C_GREEN%[OK]%C_RESET%   Reusing cached virtual environment.
)
echo.

REM [3/4] Install dependencies with visible sub-step feedback
echo %C_BOLD%[3/4] Synchronizing Build Dependencies%C_RESET%
echo   %C_GRAY%[1/4]%C_RESET% Updating pip ...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q
if errorlevel 1 goto :err

echo   %C_GRAY%[2/4]%C_RESET% Installing PyMuPDF (PDF engine) ...
"%VPY%" -m pip install pymupdf --disable-pip-version-check -q
if errorlevel 1 goto :err

echo   %C_GRAY%[3/4]%C_RESET% Installing Pillow ^& PyInstaller ...
"%VPY%" -m pip install pillow pyinstaller --disable-pip-version-check -q
if errorlevel 1 goto :err

echo   %C_GRAY%[4/4]%C_RESET% Installing tkinterdnd2 (drag-and-drop support) ...
"%VPY%" -m pip install tkinterdnd2 --disable-pip-version-check -q
if errorlevel 1 (
    echo   %C_YELLOW%[WARN]%C_RESET% tkinterdnd2 unavailable; building with standard file dialog fallback.
) else (
    echo   %C_GREEN%[OK]%C_RESET%   All dependencies ready.
)
echo.

set "EXTRA="
"%VPY%" -c "import tkinterdnd2" >nul 2>&1
if not errorlevel 1 set "EXTRA=--hidden-import tkinterdnd2 --collect-all tkinterdnd2"

set "ICON="
if exist "%HERE%app.ico" set "ICON=--icon "%HERE%app.ico""
set "ADD_DATA="
if exist "%HERE%app.ico" set "ADD_DATA=--add-data "%HERE%app.ico;.""

REM [4/4] Package executable with clean PyInstaller output
echo %C_BOLD%[4/4] Compiling Standalone Executable%C_RESET%
echo   %C_GRAY%[INFO]%C_RESET% Packaging %SRC_NAME%.exe (typically 30-90 seconds) ...
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed --log-level WARN ^
    --name "%SRC_NAME%" ^
    --distpath "%HERE%dist" --workpath "%HERE%build" --specpath "%HERE%build" ^
    --hidden-import fitz --hidden-import pymupdf ^
    --hidden-import PIL._imagingtk --hidden-import PIL._tkinter_finder ^
    --exclude-module unittest ^
    --exclude-module pydoc ^
    --exclude-module doctest ^
    --exclude-module tkinter.test ^
    --exclude-module lib2to3 ^
    --exclude-module pdb ^
    --exclude-module xmlrpc ^
    --exclude-module ftplib ^
    --exclude-module imaplib ^
    --exclude-module smtplib ^
    --exclude-module email ^
    --exclude-module http ^
    %EXTRA% %ICON% %ADD_DATA% ^
    "%SRC%"
if errorlevel 1 goto :err

if not exist "%HERE%dist\%SRC_NAME%.exe" (
    echo   %C_RED%[FAIL]%C_RESET% Output binary was not generated.
    goto :err
)

for %%A in ("%HERE%dist\%SRC_NAME%.exe") do set /a "SIZE_MB=%%~zA / 1048576"

echo.
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%
echo   %C_GREEN%%C_BOLD%[SUCCESS] Build Completed%C_RESET%
echo   %C_GRAY%Binary  :%C_RESET% %HERE%dist\%SRC_NAME%.exe (%SIZE_MB% MB)
echo   %C_GRAY%Started :%C_RESET% %START_TIME%   %C_GRAY%Finished :%C_RESET% %TIME%
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%
echo.

explorer "%HERE%dist"
pause
exit /b 0

:err
echo.
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%
echo   %C_RED%%C_BOLD%[FAILED] Build aborted. Check the error details above.%C_RESET%
echo %C_GRAY%  ------------------------------------------------------------%C_RESET%
echo.
pause
exit /b 1
