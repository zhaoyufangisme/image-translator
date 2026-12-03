; 译图 安装包脚本（Inno Setup 6）
; 安装到当前用户目录，无需管理员权限；创建桌面图标和开始菜单。

#define AppName "译图"
#define AppVersion "1.2.0"
#define AppExe "YiTu.exe"

[Setup]
AppId={{7B3C9E52-4A1D-4C8E-9F21-5D2E8A6B1F07}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=zhaoyufangisme
AppPublisherURL=https://github.com/zhaoyufangisme/image-translator
DefaultDirName={localappdata}\Programs\YiTu
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=译图_安装包_{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "chs"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "在桌面创建「译图」图标"; GroupDescription: "快捷方式:"

[Files]
Source: "..\dist\YiTu\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "立即打开「译图」"; Flags: nowait postinstall skipifsilent
