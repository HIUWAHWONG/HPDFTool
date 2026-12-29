@echo off
setlocal EnableExtensions
chcp 65001 >nul
title HPDFTool - Standalone EXE Builder

REM ---------------------------------------------------------------------------
REM  Double-click  : builds HPDFTool.py from the folder that contains this file.
REM  Drag and drop : drop any .py file onto this file to build that script.
REM  Output        : dist\<ScriptName>.exe  (dist\HPDFTool.exe for HPDFTool.py)
REM  Optional      : put app.ico next to this file to use it as the icon.
REM  The build uses --onefile --windowed (no console window).
REM ---------------------------------------------------------------------------

set "HERE=%~dp0"
set "SRC=%~1"
if "%SRC%"=="" set "SRC=%HERE%HPDFTool.py"
if not exist "%SRC%" (
    echo [ERROR] Script not found: "%SRC%"
    goto :err
)
for %%F in ("%SRC%") do (
    set "SRC_NAME=%%~nF"
    set "SRC_DIR=%%~dpF"
)
set "VENV=%HERE%.venv_build"
set "VPY=%VENV%\Scripts\python.exe"

echo ==== [1/4] Checking Python ====
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.9 or newer and tick "Add python.exe to PATH".
    goto :err
)

echo ==== [2/4] Preparing isolated build environment ====
if not exist "%VPY%" python -m venv "%VENV%"
if errorlevel 1 goto :err

echo ==== [3/4] Installing build dependencies ====
"%VPY%" -m pip install --upgrade pip -q
if errorlevel 1 goto :err
"%VPY%" -m pip install pymupdf pillow pyinstaller -q
if errorlevel 1 goto :err
"%VPY%" -m pip install tkinterdnd2 -q
if errorlevel 1 echo [WARN] tkinterdnd2 could not be installed. The .exe will build without drag-and-drop.

set "EXTRA="
"%VPY%" -c "import tkinterdnd2" >nul 2>&1
if not errorlevel 1 set "EXTRA=--hidden-import tkinterdnd2 --collect-all tkinterdnd2"

set "ICON="
if exist "%HERE%app.ico" set "ICON=--icon "%HERE%app.ico""

echo ==== [4/4] Building "%SRC_NAME%.exe" (this may take 1-2 minutes) ====
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "%SRC_NAME%" ^
    --distpath "%HERE%dist" --workpath "%HERE%build" --specpath "%HERE%build" ^
    --hidden-import fitz --hidden-import pymupdf ^
    --hidden-import PIL._imagingtk --hidden-import PIL._tkinter_finder ^
    %EXTRA% %ICON% ^
    "%SRC%"
if errorlevel 1 goto :err

if not exist "%HERE%dist\%SRC_NAME%.exe" (
    echo [ERROR] Build finished but "dist\%SRC_NAME%.exe" was not created.
    goto :err
)

echo.
echo ===========================================================================
echo  BUILD SUCCESSFUL
echo  Executable: "%HERE%dist\%SRC_NAME%.exe"
echo ===========================================================================
explorer "%HERE%dist"
pause
exit /b 0

:err
echo.
echo [ERROR] Build failed. Review the messages above.
pause
exit /b 1
