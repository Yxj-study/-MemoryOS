; Inno Setup Script for MemoryOS（拾忆）Windows 安装包
; 特性：桌面快捷方式、可选开机自启、软件升级完整保留用户数据、卸载时询问是否保留个人记忆

#define MyAppName "拾忆 MemoryOS"
#define MyAppVersion "0.2.0"
#define MyAppPublisher "MemoryOS Project"
#define MyAppExeName "MemoryOS.exe"

[Setup]
AppId={{7D59C8B2-2B26-4E90-9F53-8E771492C101}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\MemoryOS
DefaultGroupName={#MyAppName}
OutputDir=..\dist\installer
OutputBaseFilename=MemoryOS_Shiyi_Setup_{#MyAppVersion}
SetupIconFile=shiyi.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "在桌面创建「拾忆」快捷方式"; GroupDescription: "快捷方式:"
Name: "autostart"; Description: "开机自动启动拾忆"; GroupDescription: "启动选项:"; Flags: unchecked

[Files]
Source: "..\dist\MemoryOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\拾忆"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\shiyi.ico"
Name: "{autodesktop}\拾忆"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\shiyi.ico"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MemoryOS_Shiyi"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即打开 拾忆 · MemoryOS"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataPath: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataPath := ExpandConstant('{localappdata}\MemoryOS\data');
    if DirExists(DataPath) then
    begin
      if MsgBox('是否保留您的个人历史记忆数据？（强烈建议选择“是”保留数据）' + #13#10 + #13#10 + '数据目录：' + DataPath, mbConfirmation, MB_YESNO) = IDNO then
      begin
        DelTree(DataPath, True, True, True);
      end;
    end;
  end;
end;
