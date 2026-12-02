@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title KUDENKUDO VIDEO MASTER PRO v6.2.1.7
cd /d "%~dp0"

echo.
echo ============================================================
echo   KUDENKUDO VIDEO MASTER PRO v6.2.1.7 
echo   TOOL DUOC PHAT TRIEN VA PHAN PHOI MIEN PHI
echo   XIN DUNG MUA BAN HOAC GIAO DICH TOOL NAY
echo.
echo   FACEBOOK : CHUANCHEU
echo   TIKTOK   : KUDENKUDO
echo   YOUTUBE  : KUDENKUDO
echo   TELEGRAM : KUDENKUDO
echo ============================================================
echo.

:: ============================================================
:: TIM PYTHON
:: ============================================================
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

echo.
echo [LOI] Khong tim thay Python.
echo Cai Python 3.10+ tai: https://www.python.org/downloads/
echo.
pause
exit /b 1

:python_found
echo [OK] Python: %PYTHON%

echo %PYTHON% | find /i "WindowsApps" >nul
if not errorlevel 1 (
    echo.
    echo [LOI] Dang dung Microsoft Store Alias. 
    echo Hay tat python.exe trong App Execution Aliases cua Windows Settings.
    echo.
    pause
    exit /b 1
)

:: ============================================================
:: KIEM TRA TCL/TK  (sua loi "Can't find a usable init.tcl")
:: ============================================================
set "PYBASE="
"%PYTHON%" -c "import sys;print(sys.base_prefix)" > "%TEMP%\vmp_pybase.txt" 2>nul
if exist "%TEMP%\vmp_pybase.txt" set /p PYBASE=<"%TEMP%\vmp_pybase.txt"
del "%TEMP%\vmp_pybase.txt" >nul 2>&1
if defined PYBASE (
    if exist "!PYBASE!\tcl\tcl8.6\init.tcl" (
        set "TCL_LIBRARY=!PYBASE!\tcl\tcl8.6"
        set "TK_LIBRARY=!PYBASE!\tcl\tk8.6"
        echo [OK] Tcl/Tk: !PYBASE!\tcl
    ) else (
        echo.
        echo [LOI] Python cua ban thieu Tcl/Tk.
        echo Khong thay: !PYBASE!\tcl\tcl8.6\init.tcl
        echo Cach sua: mo lai file cai Python, chon Modify, tick "tcl/tk and IDLE", bam Install.
        echo.
        pause
        exit /b 1
    )
)

if not exist "%~dp0app.py" (
    echo.
    echo [LOI] Khong tim thay app.py. Hay de file run.bat chung folder voi app.py!
    echo.
    pause
    exit /b 1
)
echo [OK] app.py

:: ============================================================
:: KIEM TRA PIP
:: ============================================================
echo.
echo [..] Kiem tra pip...
"%PYTHON%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [!] Pip loi. Dang sua bang ensurepip...
    "%PYTHON%" -m ensurepip --upgrade >nul 2>&1
    
    "%PYTHON%" -m pip --version >nul 2>&1
    if errorlevel 1 (
        set "GETPIP=%TEMP%\get-pip.py"
        powershell -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12';(New-Object Net.WebClient).DownloadFile('https://bootstrap.pypa.io/get-pip.py','%GETPIP%')"
        if exist "%GETPIP%" (
            "%PYTHON%" "%GETPIP%"
            del "%GETPIP%" >nul 2>&1
        )
    )
)
echo [OK] Pip san sang

:: ============================================================
:: KIEM TRA THU VIEN (Da dong bo day du)
:: ============================================================
echo.
echo [..] Kiem tra package...
"%PYTHON%" -c "import customtkinter,pysubs2,pydub,PIL,numpy,soundfile,yt_dlp,edge_tts,deep_translator,requests,faster_whisper; from google import genai" >nul 2>&1
if errorlevel 1 (
    echo [!] Dang cai dat/cap nhat package...
    ping 8.8.8.8 -n 1 >nul 2>&1
    if errorlevel 1 (
        echo.
        echo [LOI] Khong co ket noi Internet de tai thu vien.
        pause
        exit /b 1
    )

    "%PYTHON%" -m pip install --upgrade pip || echo Khong the cap nhat pip.
    "%PYTHON%" -m pip install --upgrade customtkinter pysubs2 pydub pillow numpy soundfile edge-tts deep-translator google-genai faster-whisper requests yt-dlp
    
    if errorlevel 1 (
        echo.
        echo [LOI] Cai package that bai.
        pause
        exit /b 1
    )
)
echo [OK] Package san sang

:: Kiem tra Demucs (Tuy chon)
"%PYTHON%" -c "import demucs" >nul 2>&1
if errorlevel 1 (
    echo [Luu y] Demucs -Tach vocal chua cai. Chay lenh neu can: %PYTHON% -m pip install demucs
)

:: ============================================================
:: KIEM TRA FFMPEG
:: ============================================================
where ffmpeg >nul 2>&1
if errorlevel 1 (
    if exist "%~dp0ffmpeg.exe" (
        set "PATH=%~dp0;%PATH%"
        echo [OK] FFmpeg local
    ) else (
        echo [CANH BAO] Khong tim thay ffmpeg.exe. Tinh nang render video se bi loi!
    )
) else (
    echo [OK] FFmpeg PATH
)

:: ============================================================
:: KHOI DONG APP
:: ============================================================
:launch
echo.
echo ============================================================
echo Khoi dong ung dung...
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
    echo Luu log tai: %LOGFILE%
    pause
    exit /b %EXITCODE%
)

echo.
echo ============================================================
echo Ung dung da dong binh thuong.
echo ============================================================
exit /b 0
