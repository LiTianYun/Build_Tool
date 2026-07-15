; Build_Tool.iss — Inno Setup 安装脚本
; 用法:
;   1. 先运行 PyInstaller 打包: pyinstaller installer/build_tool.spec
;   2. 用 Inno Setup Compiler 打开此文件 → Build → Compile (Ctrl+F9)
;   3. 输出: dist\Build_Tool_Setup_vX.X.X.exe

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName=RA BMU Build Tool
AppVersion=1.0.3
AppPublisher=RA BMU Team
AppPublisherURL=https://github.com/your-org/ra-bmu-build-tool
DefaultDirName={autopf}\Build_Tool
DefaultGroupName=RA BMU Build Tool
OutputDir=..\out
OutputBaseFilename=Build_Tool_Setup_v1.0.3
UninstallDisplayIcon={app}\build_tool.exe
UninstallDisplayName=RA BMU Build Tool
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Files]
; PyInstaller 构建产物 (--onedir 输出)
Source: "..\out\build_tool\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 工程模板文件
Source: "..\templates\*"; DestDir: "{app}\templates"; Flags: ignoreversion

[Icons]
; 开始菜单
Name: "{group}\Build_Tool"; Filename: "{app}\build_tool.exe"; \
  WorkingDir: "{app}"; Comment: "启动 Build_Tool GUI"
; 桌面快捷方式
Name: "{commondesktop}\Build_Tool"; Filename: "{app}\build_tool.exe"; \
  WorkingDir: "{app}"

[Registry]
; 安装路径写入注册表 (供 BAT 薄桩 reg query 查找)
Root: HKLM; Subkey: "Software\Build_Tool"; ValueType: string; \
  ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletekey
; 版本号
Root: HKLM; Subkey: "Software\Build_Tool"; ValueType: string; \
  ValueName: "Version"; ValueData: "1.0.3"

[Code]
// 安装完成后添加到系统 PATH
procedure CurStepChanged(CurStep: TSetupStep);
var
  Path, AppDir: string;
begin
  if CurStep = ssPostInstall then
  begin
    AppDir := ExpandConstant('{app}');
    if RegQueryStringValue(HKLM,
      'SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
      'Path', Path) then
    begin
      if Pos(Uppercase(AppDir), Uppercase(Path)) = 0 then
      begin
        Path := Path + ';' + AppDir;
        RegWriteStringValue(HKLM,
          'SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
          'Path', Path);
      end;
    end;
  end;
end;

// 卸载时从 PATH 移除
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Path, AppDir: string;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    AppDir := ExpandConstant('{app}');
    if RegQueryStringValue(HKLM,
      'SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
      'Path', Path) then
    begin
      // 移除 AppDir 的所有出现形式
      StringChangeEx(Path, ';' + AppDir, '', True);
      StringChangeEx(Path, AppDir + ';', '', True);
      StringChangeEx(Path, AppDir, '', True);
      RegWriteStringValue(HKLM,
        'SYSTEM\CurrentControlSet\Control\Session Manager\Environment',
        'Path', Path);
    end;
  end;
end;
