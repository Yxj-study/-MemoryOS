; Inno Setup Script for MemoryOS（拾忆）Windows 公开测试版安装程序
; 特性：中文安装向导、自定义路径、桌面与开始菜单快捷方式、开机自启默认关闭、
;       升级完整保留个人数据、卸载默认保留数据（删除需额外明确确认）

#define MyAppName "拾忆 MemoryOS"
#define MyAppVersion "0.1.0"
#define MyAppDisplayVersion "0.1.0 Beta"
#define MyAppPublisher "MemoryOS Contributors"
#define MyAppExeName "MemoryOS.exe"

[Setup]
AppId={{7D59C8B2-2B26-4E90-9F53-8E771492C101}
AppName={#MyAppName}
AppVersion={#MyAppDisplayVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\MemoryOS
DefaultGroupName={#MyAppName}
OutputDir=..\dist\installer
OutputBaseFilename=MemoryOS-Setup-{#MyAppVersion}
SetupIconFile=shiyi.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\shiyi.ico

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "在桌面创建「拾忆」快捷方式"; GroupDescription: "快捷方式:"
Name: "autostart"; Description: "开机自动启动拾忆（默认关闭，可按需开启）"; GroupDescription: "启动选项:"; Flags: unchecked

[Files]
Source: "..\dist\MemoryOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\拾忆"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\shiyi.ico"
Name: "{group}\卸载拾忆"; Filename: "{uninstallexe}"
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
      if MsgBox('卸载已完成。您的个人历史记忆数据默认完整保留在：' + #13#10 + DataPath + #13#10 + #13#10 + '是否保留这些记忆数据？（建议点击“是”保留；点击“否”将进行二次确认后彻底删除）', mbConfirmation, MB_YESNO) = IDNO then
      begin
        if MsgBox('【二次确认】彻底删除后无法找回未备份的历史记忆与聊天记录。确定要永久删除个人数据目录吗？', mbCriticalError, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        begin
          DelTree(DataPath, True, True, True);
        end;
      end;
    end;
  end;
end;
