@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

title KUDENKUDO VIDEO MASTER PRO v0.0.1 - SETUP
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
REM 1. KIEM TRA & KHOI TAO MOI TRUONG AO (kuden_env)
REM ============================================================
set "ENV_OK="
if exist "kuden_env\Scripts\python.exe" (
    "kuden_env\Scripts\python.exe" -c "import sys; exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 set "ENV_OK=1"
)

if not defined ENV_OK (
    echo [1/6] Dang khoi tao moi truong ao kuden_env...
    if exist "kuden_env" rd /s /q "kuden_env" >nul 2>&1
    python -m venv --system-site-packages kuden_env 2>nul || py -m venv --system-site-packages kuden_env 2>nul || python -m venv kuden_env
    if errorlevel 1 (
        echo [ERROR] Khong tao duoc kuden_env. Vui long cai Python 3.10 tro len va them vao PATH.
        pause
        exit /b 1
    )
) else (
    echo [1/6] kuden_env da ton tai va hoat dong tot.
)
set "PYTHON=kuden_env\Scripts\python.exe"

REM ============================================================
REM 2. NANG CAP PIP / SETUPTOOLS / WHEEL
REM ============================================================
echo.
echo [2/6] Dang nang cap pip, setuptools, wheel...
"%PYTHON%" -m pip install --upgrade pip setuptools wheel

REM ============================================================
REM 3. CAI DAT PYTORCH (TU DONG CHON CUDA 12.6 HOAC CPU)
REM ============================================================
echo.
echo [3/6] Dang kiem tra GPU va PyTorch...
set "HAS_NVIDIA="
nvidia-smi >nul 2>&1 && set "HAS_NVIDIA=1"

"%PYTHON%" -c "import torch; exit(0 if torch.__version__ else 1)" >nul 2>&1
if errorlevel 1 (
    if defined HAS_NVIDIA (
        echo Phat hien GPU NVIDIA - dang cai PyTorch CUDA 12.6...
        "%PYTHON%" -m pip install --no-cache-dir torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
        if errorlevel 1 (
            echo [CANH BAO] Cai PyTorch CUDA that bai, chuyen sang ban CPU...
            "%PYTHON%" -m pip install --no-cache-dir torch torchvision torchaudio
        )
    ) else (
        echo Khong phat hien GPU NVIDIA - dang cai PyTorch ban CPU...
        "%PYTHON%" -m pip install --no-cache-dir torch torchvision torchaudio
    )
) else (
    echo PyTorch da duoc cai dat san. Bo qua buoc tai lai.
)

REM ============================================================
REM 4. CAI DAT THU VIEN TU requirements.txt
REM ============================================================
echo.
echo [4/6] Dang cai dat cac thu vien trong requirements.txt...
if not exist "requirements.txt" (
    echo [ERROR] Khong tim thay file requirements.txt!
    pause
    exit /b 1
)
"%PYTHON%" -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Cai dat thu vien tu requirements.txt that bai.
    pause
    exit /b 1
)

REM ============================================================
REM 5. CAI DAT ENGINE TTS TUY CHON (VIENEU-TTS & OMNIVOICE)
REM ============================================================
echo.
echo [5/6] Dang cai dat VieNeu-TTS va OmniVoice...
"%PYTHON%" -m pip install --no-cache-dir vieneu
if errorlevel 1 (
    echo [CANH BAO] Cai vieneu that bai - engine VieNeu-TTS se khong dung duoc.
    echo Cac engine khac ^(Edge, Piper, ElevenLabs, Azure...^) van hoat dong binh thuong.
) else (
    echo VieNeu-TTS da san sang.
)

if exist "omnivoice_server.py" (
    "%PYTHON%" -m pip install --no-cache-dir omnivoice
    if errorlevel 1 (
        echo [CANH BAO] Cai omnivoice that bai - OmniVoice server se khong dung duoc.
    ) else (
        echo OmniVoice da san sang.
    )
) else (
    echo Khong tim thay omnivoice_server.py - bo qua omnivoice.
)

REM ============================================================
REM 6. TAO THU MUC LAM VIEC & KIEM TRA HE THONG
REM ============================================================
echo.
echo [6/6] Dang tao thu muc va kiem tra he thong...
for %%D in (temp outputs models logs bgm voices) do (
    if not exist "%%D" mkdir "%%D"
)

"%PYTHON%" -c "import torch; print('Torch:', torch.__version__, '| CUDA:', torch.cuda.is_available(), '| GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"

if not exist "ffmpeg.exe" (
    echo [CANH BAO] Chua thay ffmpeg.exe trong thu muc tool.
)
if not exist "ffprobe.exe" (
    echo [CANH BAO] Chua thay ffprobe.exe trong thu muc tool.
)

echo.
echo ============================================================
echo   SETUP HOAN TAT!
echo   Chay file run.bat de mo phan mem.
echo ============================================================
pause
