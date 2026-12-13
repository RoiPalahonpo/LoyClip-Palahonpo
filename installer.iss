#define MyAppName "洛伊手機剪貼簿同步（啪啦本舖 Palahonpo.com）"
#define MyAppShortName "洛伊手機剪貼簿同步"
#define MyAppVersion "1.0.4"
#define MyAppPublisher "啪啦本舖洛伊 Palahonpo.com"
#define MyAppURL "https://palahonpo.com/clip/"
#define MyAppExeName "clip-bridge.exe"

[Setup]
AppId={{7E8B6E4A-2A74-4F1D-A5B2-9C7C8F6A1021}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\clip-bridge
DefaultGroupName={#MyAppShortName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=clip-bridge-Setup
SetupIconFile=clip-bridge.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=LICENSE

[Languages]
Name: "chinesetrad"; MessagesFile: "compiler:Default.isl"

[Messages]
chinesetrad.WelcomeLabel1=歡迎安裝 {#MyAppShortName}
chinesetrad.WelcomeLabel2=這套免費開源工具讓你的 iPhone / Android 手機與這台 Windows 電腦一鍵互傳文字、格式與照片。%n%n作者：{#MyAppPublisher}%n官網：{#MyAppURL}%n%n【免費防盜賣聲明】本工具完全免費、嚴禁商業販售或轉賣！若您是花錢購得，請立即申請退款並認明唯一官方網站 palahonpo.com。

[Tasks]
Name: "desktopicon"; Description: "在桌面建立捷徑（推薦，點兩下隨時叫出條碼設定頁）"; GroupDescription: "常用設定："
Name: "autostart"; Description: "開機時自動在背景啟動（省去每次手動打開）"; GroupDescription: "常用設定："; Flags: unchecked

[Files]
Source: "dist\clip-bridge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\前往官網 Palahonpo.com"; Filename: "{#MyAppURL}"
Name: "{group}\移除 {#MyAppShortName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ClipBridge"; ValueData: """{app}\{#MyAppExeName}"" --autostart"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即啟動 {#MyAppShortName}（會打開條碼設定頁）"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\logs\*"
Type: dirifempty; Name: "{app}\logs"
