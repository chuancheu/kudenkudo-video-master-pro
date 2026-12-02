; ============================================================
; installer.iss - KUDENKUDO VIDEO MASTER PRO
; Inno Setup script - bien dich bang build_installer.bat (goi ISCC.exe)
;
; QUAN TRONG: script nay dong goi CA THU MUC dist\Kudenkudo\
; (ket qua tu build.bat dung --onedir --name=Kudenkudo), khong phai
; 1 file .exe don le.
; Neu sau nay doi build.bat ve --onefile, phai sua lai [Files] ben duoi.
; ============================================================

#define MyAppName "KUDENKUDO VIDEO MASTER PRO"
#define MyAppVersion "6.2.0"
#define MyAppPublisher "KUDENKUDO"
#define MyAppExeName "Kudenkudo.exe"
#define MyAppURL "https://tiktok.com/kudenkudo"

[Setup]
AppId={{8F2A6C1E-9B4D-4E7A-BF3C-1A2B3C4D5E6F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
VersionInfoVersion=6.2.0

; Cai vao thu muc KHONG co dau/khoang trang, tranh loi FFmpeg subtitle
; filter path escaping da gap truoc day (xem README - muc Xu ly loi).
; Dung LocalAppData (theo tung user) de KHONG can quyen Admin khi cai.
DefaultDirName={localappdata}\KUDENKUDO\VideoMasterPro
DefaultGroupName=KUDENKUDO Video Master Pro
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64

; icon.ico duoc build.bat tu tao neu chua co, nen luc build_installer.bat
; chay thi file nay da ton tai san.
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

OutputDir=installer_output
OutputBaseFilename=VideoMasterPro_v{#MyAppVersion}_Setup

Compression=lzma2
SolidCompression=yes
WizardStyle=modern

; Khong nen lai cac file da nen san (model .onnx, video mau...) de build nhanh hon
CompressionThreads=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tao shortcut ngoai Desktop"; GroupDescription: "Shortcut bo sung:"; Flags: unchecked

[Files]
; Dong goi TOAN BO thu muc dist\Kudenkudo\ (build --onedir cua PyInstaller,
; --name=Kudenkudo trong build.bat) bao gom Kudenkudo.exe, cac file
; _internal/*.dll, va cac file ho tro (piper.exe, run.bat...) da duoc
; build.bat copy vao san o buoc [6/6].
Source: "dist\Kudenkudo\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Go cai dat {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Khoi dong {#MyAppName} ngay"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Xoa cache/log tao ra trong luc chay (khong xoa config nguoi dung neu muon
; giu lai khi cai lai ban moi - bo dong nay neu muon giu vmp_config.json)
Type: filesandordirs; Name: "{app}\build"
Type: files; Name: "{app}\error.log"