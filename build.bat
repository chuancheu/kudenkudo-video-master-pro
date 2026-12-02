@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Build Kudenkudo.exe - KUDENKUDO v6.2.0
cd /d "%~dp0"

echo.
echo ============================================================
echo   KUDENKUDO VIDEO MASTER PRO v6.2.0 - PyInstaller Build
echo ============================================================
echo.

:: ============================================================
:: TIM PYTHON (uu tien kuden_env truoc, giong run.bat/setup.bat)
:: ============================================================
set "PYTHON="

if exist "%~dp0kuden_env\Scripts\python.exe" (
    set "PYTHON=%~dp0kuden_env\Scripts\python.exe"
    echo [OK] Dung Python trong kuden_env.
    goto :py_found
)

if exist "%~dp0vmp_env\Scripts\python.exe" (
    set "PYTHON=%~dp0vmp_env\Scripts\python.exe"
    echo [OK] Dung Python trong vmp_env ^(moi truong cu^).
    goto :py_found
)

where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON=python"
    goto :py_found
)

for %%v in (313 312 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" (
        set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
        goto :py_found
    )
)

for /f "tokens=2*" %%a in ('reg query "HKCU\Software\Python\PythonCore" /s /v ExecutablePath 2^>nul') do (
    if exist "%%b" (
        set "PYTHON=%%b"
        goto :py_found
    )
)

echo [LOI] Khong tim thay Python.
echo       Tai tai: https://python.org/downloads
echo       Hoac chay setup.bat truoc de tao kuden_env.
pause
exit /b 1

:py_found
echo [OK] Python: %PYTHON%

:: Kiem tra file nguon
if not exist "app.py" (
    echo [LOI] Khong tim thay app.py
    pause & exit /b 1
)

:: ============================================================
:: [1/6] CAI THU VIEN PYTHON
:: ============================================================
echo.
echo [1/6] Cai dat thu vien Python...
:: LUU Y: dung "google-genai" (SDK moi, import la "google.genai") de khop
:: voi cach run.bat/setup.bat kiem tra ("from google import genai").
:: KHONG dung "google-generativeai" - SDK cu, se gay thieu module khi chay
:: ban build neu step2_translate.py dang dung SDK moi.
:: Da bo "viettts" - VietTTS va CosyVoice khong con la 1 phan cua tool.
"%PYTHON%" -m pip install ^
    customtkinter ^
    pysubs2 ^
    pysrt ^
    faster-whisper ^
    deep-translator ^
    pydub ^
    edge-tts ^
    pillow ^
    google-genai ^
    requests ^
    yt-dlp ^
    soundfile ^
    numpy ^
    python-docx ^
    elevenlabs ^
    azure-cognitiveservices-speech ^
    pyinstaller ^
    --quiet --upgrade
if errorlevel 1 (
    echo [LOI] Cai thu vien that bai!
    pause & exit /b 1
)
echo [OK] Thu vien da san sang.

:: python-vlc: tuy chon (nhung video preview trong app), khong chan build
:: neu loi - nut Play se tu fallback mo bang trinh phat mac dinh.
"%PYTHON%" -m pip install python-vlc --quiet --upgrade
if errorlevel 1 (
    echo [!] Cai python-vlc that bai - bo qua, khong anh huong ban build.
) else (
    echo [OK] python-vlc da san sang.
)

:: ============================================================
:: [2/6] KIEM TRA / TAI FFMPEG
:: ============================================================
echo.
echo [2/6] Kiem tra FFmpeg...
where ffmpeg >nul 2>&1
if errorlevel 1 (
    if exist "ffmpeg.exe" (
        echo [OK] FFmpeg co san trong thu muc hien tai.
    ) else (
        echo [!] FFmpeg chua co - dang tai ve...
        if not exist "ffmpeg_bin" mkdir ffmpeg_bin
        powershell -Command "Invoke-WebRequest -Uri 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' -OutFile 'ffmpeg_bin\ffmpeg.zip' -UseBasicParsing"
        powershell -Command "Expand-Archive -Path 'ffmpeg_bin\ffmpeg.zip' -DestinationPath 'ffmpeg_bin' -Force"
        for /r "ffmpeg_bin" %%f in (ffmpeg.exe)  do if exist "%%f" copy /y "%%f" "." >nul
        for /r "ffmpeg_bin" %%f in (ffprobe.exe) do if exist "%%f" copy /y "%%f" "." >nul
        echo [OK] FFmpeg da tai xong.
    )
) else (
    echo [OK] FFmpeg co trong PATH - copy vao thu muc...
    for /f "tokens=*" %%i in ('where ffmpeg')  do copy /y "%%i" "." >nul 2>&1
    for /f "tokens=*" %%i in ('where ffprobe') do copy /y "%%i" "." >nul 2>&1
)

:: Kiem tra Piper (binary + DLL) - khong bat buoc, chi canh bao
if not exist "piper.exe" (
    echo [!] Khong thay piper.exe trong thu muc goc - engine Piper se khong
    echo     hoat dong trong ban build. Chay setup.bat de tai, hoac bo qua
    echo     neu khong dung Piper.
) else (
    echo [OK] piper.exe co san - se duoc dong goi kem theo.
)

:: ============================================================
:: [3/6] CHUAN BI ICON
:: ============================================================
echo.
echo [3/6] Chuan bi icon...
if not exist "icon.ico" (
    "%PYTHON%" -c "from PIL import Image,ImageDraw;img=Image.new('RGB',(256,256),(31,111,235));d=ImageDraw.Draw(img);d.rectangle([10,10,246,246],outline=(255,255,255),width=6);d.text((50,85),'VMP',fill='white');img.save('icon.ico')"
    echo [OK] icon.ico da tao.
) else (
    echo [OK] icon.ico co san.
)

:: ============================================================
:: [4/6] DON DEP BUILD CU
:: ============================================================
echo.
echo [4/6] Don dep build cu...
if exist "build" rmdir /s /q "build"
if exist "Kudenkudo.spec" del /q "Kudenkudo.spec"
if exist "VideoMasterPro.spec" del /q "VideoMasterPro.spec"

:: ============================================================
:: [5/6] PYINSTALLER
:: ============================================================
echo.
echo [5/6] Dang dong goi bang PyInstaller...
echo       (Co the mat 5-15 phut - vui long doi...)
echo.

:: Ten build --name=Kudenkudo phai khop dung MyAppExeName trong
:: installer.iss (Kudenkudo.exe) - doi 1 trong 2 cho ma khong doi cho
:: kia se lam installer khong tim thay file thuc thi sau khi cai.
::
:: Module noi bo (khong phai pip package) can --add-data de PyInstaller
:: chac chan tim thay, dac biet cac module chi import trong try/except
:: (vd: engines/*.py trong step3_voiceover.py) ma static analysis co the bo sot.
"%PYTHON%" -m PyInstaller ^
    --noconfirm ^
    --onedir ^
    --noupx ^
    --windowed ^
    --icon=icon.ico ^
    --name=Kudenkudo ^
    --add-data="config.py;." ^
    --add-data="pipeline.py;." ^
    --add-data="step1_stt.py;." ^
    --add-data="step2_translate.py;." ^
    --add-data="step3_voiceover.py;." ^
    --add-data="step_story_reader.py;." ^
    --add-data="step_image_render.py;." ^
    --add-data="step_story_video.py;." ^
    --add-data="video_player_widget.py;." ^
    --add-data="step4_render.py;." ^
    --add-data="updater.py;." ^
    --add-data="version.json;." ^
    --add-data="server_manager.py;." ^
    --add-data="tts_server_panel.py;." ^
    --add-data="timeline_widget.py;." ^
    --add-data="ads_config.py;." ^
    --add-data="omnivoice_server.py;." ^
    --add-data="engines;engines" ^
    --add-binary="ffmpeg.exe;." ^
    --add-binary="ffprobe.exe;." ^
    --hidden-import=customtkinter ^
    --hidden-import=faster_whisper ^
    --hidden-import=deep_translator ^
    --hidden-import=pydub ^
    --hidden-import=edge_tts ^
    --hidden-import=pysubs2 ^
    --hidden-import=pysrt ^
    --hidden-import=PIL ^
    --hidden-import=tiktoken ^
    --hidden-import=huggingface_hub ^
    --hidden-import=tokenizers ^
    --hidden-import=google.genai ^
    --hidden-import=requests ^
    --hidden-import=yt_dlp ^
    --hidden-import=soundfile ^
    --hidden-import=numpy ^
    --hidden-import=docx ^
    --hidden-import=vlc ^
    --hidden-import=urllib.request ^
    --hidden-import=urllib.error ^
    --hidden-import=json ^
    --hidden-import=elevenlabs ^
    --hidden-import=azure.cognitiveservices.speech ^
    --hidden-import=engines.piper_engine ^
    --hidden-import=engines.vits_engine ^
    --hidden-import=engines.vieneu_engine ^
    --hidden-import=engines.vbee_engine ^
    --hidden-import=engines.edge_engine ^
    --hidden-import=engines.omnivoice_engine ^
    --hidden-import=engines.elevenlabs_engine ^
    --hidden-import=engines.azure_engine ^
    --collect-all=customtkinter ^
    --collect-all=faster_whisper ^
    --collect-all=ctranslate2 ^
    --collect-all=edge_tts ^
    --collect-all=docx ^
    --exclude-module=matplotlib ^
    --exclude-module=scipy ^
    --exclude-module=pandas ^
    --exclude-module=notebook ^
    --exclude-module=IPython ^
    app.py

if errorlevel 1 (
    echo.
    echo [LOI] PyInstaller that bai! Xem log ben tren.
    pause
    exit /b 1
)

:: ============================================================
:: [6/6] COPY FILE HO TRO VAO THU MUC ONEDIR
:: ============================================================
:: Voi --onedir, PyInstaller tao thu muc dist\Kudenkudo\ chua
:: Kudenkudo.exe + cac file .dll/_internal can thiet - KHONG con la
:: 1 file .exe don le nhu --onefile truoc day. Cac file ho tro (run.bat,
:: piper.exe...) can nam CUNG thu muc nay de nguoi dung chi
:: can copy/nen ca thu muc dist\Kudenkudo\ la du dung duoc.
set "DIST_DIR=dist\Kudenkudo"
echo.
echo [6/6] Copy cac file ho tro vao %DIST_DIR%\...

if not exist "%DIST_DIR%\Kudenkudo.exe" (
    echo [LOI] Khong thay %DIST_DIR%\Kudenkudo.exe - PyInstaller co the
    echo       da that bai o buoc truoc. Kiem tra lai log ben tren.
    pause
    exit /b 1
)

if exist "piper.exe" (
    for %%F in (piper.exe *.dll) do if exist "%%F" copy /y "%%F" "%DIST_DIR%\" >nul
    if exist "espeak-ng-data" xcopy "espeak-ng-data" "%DIST_DIR%\espeak-ng-data\" /E /Y /I >nul
    echo [OK] Piper + du lieu di kem da copy vao %DIST_DIR%\.
)
if exist "run.bat" copy /y "run.bat" "%DIST_DIR%\" >nul

:: Tinh kich thuoc CA THU MUC (khong the dung %%~zf voi thu muc - phai
:: dung PowerShell de cong don dung luong toan bo file ben trong).
for /f "usebackq delims=" %%S in (`powershell -NoProfile -Command "[math]::Round((Get-ChildItem -Recurse '%DIST_DIR%' ^| Measure-Object -Property Length -Sum).Sum / 1MB)"`) do set "FSIZE_MB=%%S"

echo.
echo ============================================================
echo  BUILD THANH CONG!
echo.
echo  Thu muc: %DIST_DIR%\
echo  File chay: %DIST_DIR%\Kudenkudo.exe
echo  Tong dung luong: ~%FSIZE_MB% MB
echo.
echo  Buoc tiep theo:
echo    Chay build_installer.bat de tao wizard installer
echo    ^(installer.iss can dong goi CA THU MUC %DIST_DIR%\,
echo     khong chi 1 file .exe nhu truoc - kiem tra lai Source: trong .iss^)
echo ============================================================
echo.

if exist "dist" explorer "dist"
pause
