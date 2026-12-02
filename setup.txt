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



REM ============================================================
REM 1. CHECK PYTHON ENV
REM ============================================================

set "ENV_OK="
if exist "kuden_env\Scripts\python.exe" (
    "kuden_env\Scripts\python.exe" -c "exit(0)" >nul 2>&1
    if not errorlevel 1 set "ENV_OK=1"
)

if not defined ENV_OK (
    echo [1/8] Dang khoi tao moi truong kuden_env...
    if exist "kuden_env" rd /s /q "kuden_env" >nul 2>&1
    python -m venv --system-site-packages kuden_env 2>nul || py -m venv --system-site-packages kuden_env 2>nul || python -m venv kuden_env
    if errorlevel 1 (
        echo [ERROR] Khong tao duoc kuden_env. Vui long cai Python 3.10 tro len.
        pause
        exit /b 1
    )
) else (
    echo [1/8] kuden_env da ton tai va hoat dong tot
)
set PYTHON=kuden_env\Scripts\python.exe


echo.
echo ============================================================
echo 2. UPDATE PIP
echo ============================================================

%PYTHON% -m pip install --upgrade pip setuptools wheel



echo.
echo ============================================================
echo 3. REMOVE OLD TORCH
echo ============================================================


%PYTHON% -m pip uninstall torch torchvision torchaudio -y


echo.
echo Xoa pip cache...

%PYTHON% -m pip cache purge



echo.
echo ============================================================
echo 4. INSTALL PYTORCH CUDA 12.6
echo ============================================================


%PYTHON% -m pip install --no-cache-dir ^
torch torchvision torchaudio ^
--index-url https://download.pytorch.org/whl/cu126


if errorlevel 1 (

echo [ERROR] Torch CUDA install failed
pause
exit /b 1

)



echo.
echo ============================================================
echo 5. INSTALL VIDEO TOOL DEPENDENCIES
echo ============================================================


%PYTHON% -m pip install --upgrade --no-cache-dir  ^
customtkinter ^
Pillow ^
packaging ^
pysrt ^
pysubs2 ^
requests ^
python-vlc ^
mutagen ^
python-docx ^
edge-tts ^
azure-cognitiveservices-speech ^
elevenlabs ^
faster-whisper ^
google-genai ^
deep-translator ^
pydub ^
soundfile ^
numpy ^
scipy ^
librosa ^
flask ^
yt-dlp ^
transformers ^
accelerate ^
sentencepiece ^
protobuf ^
huggingface_hub ^
demucs ^
piper-tts ^
pyinstaller
%PYTHON% -c "import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)" >nul 2>&1 && %PYTHON% -m pip install audioop-lts >nul 2>&1



echo.
echo ============================================================
echo 6. INSTALL VIENEU-TTS (Tieng Viet, offline)
echo ============================================================


%PYTHON% -m pip install --no-cache-dir vieneu

if errorlevel 1 (

echo [CANH BAO] Cai vieneu that bai - engine VieNeu-TTS se khong dung duoc.
echo Cac engine khac ^(Edge, Piper, ElevenLabs...^) van hoat dong binh thuong.

) else (

echo VieNeu-TTS da san sang. Lan dau chay app se tu tai model tu HuggingFace.

)



echo.
echo ============================================================
echo 7. INSTALL OMNIVOICE
echo ============================================================


if exist requirements.txt (

echo Tim thay requirements.txt

%PYTHON% -m pip install --no-cache-dir -r requirements.txt

)


if exist omnivoice_server.py (

echo Tim thay OmniVoice server

%PYTHON% -m pip install omnivoice

) else (

echo Khong tim thay omnivoice_server.py
echo Bo qua package omnivoice

)



echo.
echo ============================================================
echo 8. CREATE FOLDER STRUCTURE
echo ============================================================


if not exist temp mkdir temp
if not exist outputs mkdir outputs
if not exist models mkdir models
if not exist logs mkdir logs



echo.
echo ============================================================
echo CHECK CUDA
echo ============================================================


%PYTHON% -c "import torch;print('Torch:',torch.__version__);print('CUDA:',torch.cuda.is_available());print('GPU:',torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE')"



echo.
echo ============================================================
echo.
echo   SETUP HOAN TAT
echo.
echo   Engine TTS ho tro: Edge, Azure, ElevenLabs, Vbee, VieNeu-TTS,
echo   VieNeu-TTS Hoi thoai, Piper, OmniVoice
echo   ^(CosyVoice da bi go bo khoi tool - khong con dung nua^)
echo.
echo   Chay bang kuden_env
echo.
echo ============================================================


pause
