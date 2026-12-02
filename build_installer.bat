@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Build Installer - KUDENKUDO VIDEO MASTER PRO v6.2.0
cd /d "%~dp0"

echo.
echo ============================================================
echo   KUDENKUDO VIDEO MASTER PRO v6.2.0 - Tao Installer Wizard
echo ============================================================
echo.

:: Kiem tra EXE da build chua
:: LUU Y: build.bat dung --onedir (khong phai --onefile) de giam canh
:: bao virus gia tren Google Drive/Windows Defender, nen ket qua build
:: nam trong THU MUC dist\Kudenkudo\, khong phai 1 file .exe don le.
:: Ten exe la Kudenkudo.exe - phai khop voi MyAppExeName trong installer.iss.
if not exist "dist\Kudenkudo\Kudenkudo.exe" (
    echo [LOI] Chua co dist\Kudenkudo\Kudenkudo.exe
    echo       Chay build.bat truoc!
    echo.
    pause
    exit /b 1
)
echo [OK] dist\Kudenkudo\Kudenkudo.exe ton tai.

:: Kiem tra installer.iss
if not exist "installer.iss" (
    echo [LOI] Khong tim thay installer.iss
    pause
    exit /b 1
)
echo [OK] installer.iss ton tai.

:: Tim ISCC.exe (Inno Setup Compiler) - thu nhieu phien ban
set "ISCC="

for %%v in (6 5) do (
    if exist "%ProgramFiles(x86)%\Inno Setup %%v\ISCC.exe" (
        set "ISCC=%ProgramFiles(x86)%\Inno Setup %%v\ISCC.exe"
        goto :iscc_found
    )
    if exist "%ProgramFiles%\Inno Setup %%v\ISCC.exe" (
        set "ISCC=%ProgramFiles%\Inno Setup %%v\ISCC.exe"
        goto :iscc_found
    )
)

:: Chua cai Inno Setup
echo.
echo [!] Inno Setup chua duoc cai dat.
echo.
echo     Cach 1: winget install JRSoftware.InnoSetup
echo     Cach 2: Tai tai https://jrsoftware.org/isdl.php
echo.
set /p CHOICE=Cai Inno Setup bang winget ngay bay gio? (Y/N): 
if /i "%CHOICE%"=="Y" (
    echo Dang cai Inno Setup...
    winget install JRSoftware.InnoSetup --silent --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo [LOI] Cai that bai. Vui long cai tay roi chay lai.
        pause
        exit /b 1
    )
    for %%v in (6 5) do (
        if exist "%ProgramFiles(x86)%\Inno Setup %%v\ISCC.exe" (
            set "ISCC=%ProgramFiles(x86)%\Inno Setup %%v\ISCC.exe"
            goto :iscc_found
        )
        if exist "%ProgramFiles%\Inno Setup %%v\ISCC.exe" (
            set "ISCC=%ProgramFiles%\Inno Setup %%v\ISCC.exe"
            goto :iscc_found
        )
    )
    echo [LOI] Van khong tim thay ISCC.exe. Thu cai lai thu cong.
    pause
    exit /b 1
) else (
    echo Vui long cai Inno Setup roi chay lai file nay.
    pause
    exit /b 1
)

:iscc_found
echo [OK] Inno Setup: %ISCC%
echo.

:: Tao icon mac dinh neu chua co
if not exist "icon.ico" (
    echo [!] Khong co icon.ico - tao icon mac dinh...
    python -c "from PIL import Image,ImageDraw;img=Image.new('RGB',(256,256),(31,111,235));d=ImageDraw.Draw(img);d.rectangle([10,10,246,246],outline=(255,255,255),width=6);d.text((50,85),'VMP',fill='white');img.save('icon.ico')"
    if errorlevel 1 echo [WARN] Khong tao duoc icon. Bo qua.
)

:: Nhac nho cac file ho tro can co trong dist\Kudenkudo\ truoc khi dong
:: goi installer (build.bat da tu copy cac file nay o buoc [6/6], chi
:: kiem tra lai cho chac)
if not exist "dist\Kudenkudo\run.bat" (
    echo [!] Khong thay dist\Kudenkudo\run.bat - kiem tra lai buoc [6/6] cua build.bat
)
if exist "piper.exe" if not exist "dist\Kudenkudo\piper.exe" (
    echo [!] Co piper.exe o goc nhung khong thay trong dist\Kudenkudo\ - kiem tra lai build.bat
)

echo.
echo [QUAN TRONG] installer.iss can duoc cap nhat de dong goi CA THU MUC
echo   dist\Kudenkudo\ ^(bao gom tat ca file/DLL ben trong^), khong con
echo   chi 1 file .exe don le nhu ban --onefile truoc day. Vi du dong
echo   [Files] trong installer.iss can dang:
echo     Source: "dist\Kudenkudo\*"; DestDir: "{app}"; Flags: recursesubdirs
echo   Neu installer.iss hien tai chi co 1 dong Source tro toi file .exe
echo   don le, ban build se THIEU cac file .dll/_internal can thiet.
echo.

:: Tao thu muc output neu chua co
if not exist "installer_output" mkdir installer_output

:: Compile
echo [>>] Dang bien dich installer.iss...
echo.
"%ISCC%" installer.iss

if errorlevel 1 (
    echo.
    echo [LOI] Bien dich that bai!
    echo       Xem log ben tren de biet nguyen nhan.
    pause
    exit /b 1
)

:: Ket qua
echo.
echo ============================================================
echo  THANH CONG!
echo.
echo  File: installer_output\VideoMasterPro_v6.2.0_Setup.exe
echo.
echo  ^(Ten file chinh xac phu thuoc vao OutputBaseFilename trong
echo   installer.iss - kiem tra lai trong thu muc installer_output\
echo   neu ten khac voi ghi chu tren.^)
echo.
echo  Gui file nay cho nguoi dung:
echo  Ho chi can double-click va nhan Next - Finish
echo ============================================================
echo.

if exist "installer_output" explorer "installer_output"
pause
