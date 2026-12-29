@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

title KUDENKUDO VIDEO MASTER PRO v0.0.1
cd /d "%~dp0"

echo.
echo ============================================================
echo   KUDENKUDO VIDEO MASTER PRO v0.0.1
echo   TOOL DUOC PHAT TRIEN VA PHAN PHOI MIEN PHI
echo   XIN DUNG MUA BAN HOAC GIAO DICH TOOL NAY
echo.
echo   FACEBOOK : CHUANCHEU
echo   TIKTOK   : KUDENKUDO
echo   YOUTUBE  : KUDENKUDO
echo   TELEGRAM : KUDENKUDO
echo ============================================================
echo.

REM ============================================================
REM 1. TIM PYTHON (uu tien kuden_env)
REM ============================================================
set "PYTHON="

if exist "%~dp0kuden_env\Scripts\python.exe" (
    "%~dp0kuden_env\Scripts\python.exe" -c "exit(0)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON=%~dp0kuden_env\Scripts\python.exe"
        goto :python_found
    )
)

if exist "%~dp0vmp_env\Scripts\python.exe" (
    "%~dp0vmp_env\Scripts\python.exe" -c "exit(0)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON=%~dp0vmp_env\Scripts\python.exe"
        goto :python_found
    )
)

for %%P in (python.exe python3.exe) do (
    for /f "delims=" %%I in ('where %%P 2^>nul') do (
        set "PYTHON=%%I"
        goto :python_found
    )
)

for %%V in (313 312 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
        goto :python_found
    )
    if exist "%ProgramFiles%\Python%%V\python.exe" (
        set "PYTHON=%ProgramFiles%\Python%%V\python.exe"
        goto :python_found
    )
)

echo [LOI] Khong tim thay Python 3.10+. Vui long chay setup.bat truoc.
pause
exit /b 1

:python_found
echo [OK] Python: %PYTHON%

echo %PYTHON% | find /i "WindowsApps" >nul
if not errorlevel 1 (
    echo [LOI] Dang dung Microsoft Store Alias.
    echo Hay tat python.exe trong App Execution Aliases hoac chay setup.bat.
    pause
    exit /b 1
)

REM ============================================================
REM 2. KIEM TRA TCL/TK & APP.PY
REM ============================================================
set "PYBASE="
for /f "delims=" %%B in ('"%PYTHON%" -c "import sys;print(sys.base_prefix)" 2^>nul') do set "PYBASE=%%B"
if defined PYBASE (
    if exist "!PYBASE!\tcl\tcl8.6\init.tcl" (
        set "TCL_LIBRARY=!PYBASE!\tcl\tcl8.6"
        set "TK_LIBRARY=!PYBASE!\tcl\tk8.6"
        echo [OK] Tcl/Tk: !PYBASE!\tcl
    ) else (
        echo [LOI] Python thieu Tcl/Tk (!PYBASE!\tcl\tcl8.6\init.tcl^).
        echo Mo lai bo cai Python -^> Modify -^> tick "tcl/tk and IDLE" -^> Install.
        pause
        exit /b 1
    )
)

if not exist "%~dp0app.py" (
    echo [LOI] Khong tim thay app.py trong thu muc hien tai.
    pause
    exit /b 1
)
echo [OK] app.py

REM ============================================================
REM 3. KIEM TRA THU VIEN COT LOI
REM ============================================================
"%PYTHON%" -c "import customtkinter,pysubs2,pydub,PIL,numpy,soundfile,yt_dlp,edge_tts,deep_translator,requests,faster_whisper; from google import genai" >nul 2>&1
if errorlevel 1 (
    echo [!] Thieu thu vien. Dang tu dong cai tu requirements.txt...
    if exist "%~dp0requirements.txt" (
        "%PYTHON%" -m pip install --upgrade -r "%~dp0requirements.txt"
        if errorlevel 1 (
            echo [LOI] Cai thu vien that bai. Vui long chay setup.bat.
            pause
            exit /b 1
        )
    ) else (
        echo [LOI] Khong tim thay requirements.txt. Vui long chay setup.bat.
        pause
        exit /b 1
    )
)
echo [OK] Thu vien san sang

REM ============================================================
REM 4. UU TIEN FFMPEG LOCAL TRONG THU MUC TOOL
REM ============================================================
if exist "%~dp0ffmpeg.exe" (
    set "PATH=%~dp0;%PATH%"
    echo [OK] FFmpeg local
) else (
    where ffmpeg >nul 2>&1
    if errorlevel 1 (
        echo [CANH BAO] Khong tim thay ffmpeg.exe. Tinh nang render video co the bi loi!
    ) else (
        echo [OK] FFmpeg PATH
    )
)

REM ============================================================
REM 5. KHOI DONG UNG DUNG
REM ============================================================
echo.
echo ============================================================
echo   Dang khoi dong Kudenkudo Video Master Pro v0.0.1...
echo ============================================================
set "LOGFILE=%~dp0error.log"
if exist "%LOGFILE%" del "%LOGFILE%" >nul 2>&1

"%PYTHON%" "%~dp0app.py" 2>"%LOGFILE%"
set "EXITCODE=%ERRORLEVEL%"

if %EXITCODE% neq 0 (
    echo.
    echo ============================================================
    echo [LOI] App thoat voi ma loi: %EXITCODE%
    echo ============================================================
    if exist "%LOGFILE%" (
        echo --- NOI DUNG LOI (error.log) ---
        type "%LOGFILE%"
        echo ---------------------------------
    )
    echo Da luu log tai: %LOGFILE%
    pause
    exit /b %EXITCODE%
)

echo.
echo Ung dung da dong binh thuong.
exit /b 0
