; 流放实验室桌面悬浮助手 v3.2.9 · 纯 Rust (Tauri v2) 官方 Windows 安装包脚本
; 特性：沿用 v2.x 同款 AppId 实现平滑原地升级、自动清理旧版 PyInstaller _internal 残留、
;      完整保留 %APPDATA%\PoE2LabOverlay\config.json 与全部补丁备份、免管理员每用户安装！

#ifndef MyAppVersion
  #define MyAppVersion "3.2.9"
#endif

[Setup]
AppId={{B7D5A3E4-9C41-4F2A-8E11-5F2B8A90E201}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
AppName=流放实验室桌面悬浮助手
AppVerName=流放实验室桌面悬浮助手 v{#MyAppVersion}
AppPublisher=流放实验室 (poe2lab.cc)
AppPublisherURL=https://poe2lab.cc
AppSupportURL=https://poe2lab.cc/?desktop=1
AppUpdatesURL=https://poe2lab.cc/?desktop=1
DefaultDirName={autopf}\PoE2LabOverlay
DefaultGroupName=流放实验室桌面悬浮助手
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=release_out
OutputBaseFilename=PoE2Lab_Overlay_Setup
SetupIconFile=src-tauri\icons\icon.ico
UninstallDisplayIcon={app}\PoE2LabOverlay.exe
UninstallDisplayName=流放实验室桌面悬浮助手 v3 (PoE2 Lab Overlay)
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
DisableProgramGroupPage=yes
DisableWelcomePage=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
SetupWindowTitle=安装 — %1
WelcomeLabel1=欢迎安装 流放实验室桌面悬浮助手 v{#MyAppVersion} (纯 Rust 架构)
WelcomeLabel2=本向导将在您的电脑上安装 [name/ver]（PoE2 1.0 国际服 + 腾讯国服二合一查价、补丁、过滤与搬砖工作台）。%n%n全新纯 Rust (Tauri v2) 原生架构，零 Python 运行库秒开启动；支持一键安装中心与进阶自定义工坊分家、内置一键登录自动绑定 POESESSID、8套过滤×6套主题与5套原创女声音效、双模式实时物价浮窗与炸坟最优决策顾问。%n%n升级安装不会丢失您的原有配置与客户端备份。点击「下一步」继续。
SelectDirLabel3=安装程序将把软件安装到以下目录（默认无需管理员权限，支持平滑原地覆盖升级）：
SelectTasksLabel2=请选择需要创建的快捷方式：
ReadyLabel1=准备就绪，点击「安装」开始写入文件。
FinishedHeadingLabel=流放实验室桌面悬浮助手 v{#MyAppVersion} 安装完成
FinishedLabelNoIcons=安装已完成，您可以立即启动流放实验室桌面悬浮助手。
FinishedLabel=安装已完成。您可以通过桌面快捷方式随时启动，或勾选下方选项立即运行。
ButtonNext=下一步 >
ButtonBack=< 上一步
ButtonInstall=开始安装
ButtonFinish=完成
ButtonCancel=取消
ClickFinish=点击「完成」退出安装向导。

[InstallDelete]
; 升级自 v2.x PyInstaller 版本时，自动清理旧版 _internal 目录，不碰 %APPDATA% 配置与备份
Type: filesandordirs; Name: "{app}\_internal"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式（推荐）"; GroupDescription: "快捷方式："

[Files]
Source: "release_stage\PoE2LabOverlay\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\流放实验室桌面悬浮助手"; Filename: "{app}\PoE2LabOverlay.exe"; IconFilename: "{app}\PoE2LabOverlay.exe"
Name: "{group}\卸载流放实验室桌面悬浮助手"; Filename: "{uninstallexe}"
Name: "{autodesktop}\流放实验室桌面悬浮助手"; Filename: "{app}\PoE2LabOverlay.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PoE2LabOverlay.exe"; Description: "立即启动 流放实验室桌面悬浮助手 v{#MyAppVersion}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\PoE2LabOverlay.exe"; Flags: nowait skipifnotsilent
