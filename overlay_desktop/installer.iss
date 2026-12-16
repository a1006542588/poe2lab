; 流放实验室桌面悬浮助手 · Inno Setup 6 官方 Windows 安装包脚本 (v2.0+)
; 特性：免管理员每用户安装 (%LOCALAPPDATA%\Programs\PoE2LabOverlay)、零 _MEI 临时解压、支持静默原地在线自动升级

#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif

[Setup]
AppId={{B7D5A3E4-9C41-4F2A-8E11-5F2B8A90E201}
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
OutputDir=dist
OutputBaseFilename=PoE2Lab_Overlay_Setup
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\PoE2LabOverlay.exe
UninstallDisplayName=流放实验室桌面悬浮助手 (PoE2 Lab Overlay)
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
WelcomeLabel1=欢迎安装 流放实验室桌面悬浮助手
WelcomeLabel2=本向导将在您的电脑上安装 [name/ver]（PoE2 1.0 国际服 + 腾讯国服二合一查价与搬砖工作台）。%n%n采用独立目录安装，零临时解压秒开启动，支持应用内在线自动更新。%n%n点击「下一步」继续。
SelectDirLabel3=安装程序将把软件安装到以下目录（默认无需管理员权限，支持应用内静默更新）：
SelectTasksLabel2=请选择需要创建的快捷方式：
ReadyLabel1=准备就绪，点击「安装」开始写入文件。
FinishedHeadingLabel=流放实验室桌面悬浮助手 安装完成
FinishedLabelNoIcons=安装已完成，您可以立即启动流放实验室桌面悬浮助手。
FinishedLabel=安装已完成。您可以通过桌面快捷方式随时启动，或勾选下方选项立即运行。
ButtonNext=下一步 >
ButtonBack=< 上一步
ButtonInstall=开始安装
ButtonFinish=完成
ButtonCancel=取消
ClickFinish=点击「完成」退出安装向导。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式（推荐）"; GroupDescription: "快捷方式："

[Files]
Source: "dist\PoE2LabOverlay\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "manual.html"; DestDir: "{app}"; DestName: "使用说明.html"; Flags: ignoreversion
Source: "启动前必看.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\zhtw_LICENSE"; DestDir: "{app}\licenses"; Flags: ignoreversion skipifsourcedoesntexist
Source: "assets\zhtw_THIRD-PARTY-NOTICES.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\流放实验室桌面悬浮助手"; Filename: "{app}\PoE2LabOverlay.exe"; IconFilename: "{app}\PoE2LabOverlay.exe"
Name: "{group}\离线使用说明"; Filename: "{app}\使用说明.html"
Name: "{group}\卸载流放实验室桌面悬浮助手"; Filename: "{uninstallexe}"
Name: "{autodesktop}\流放实验室桌面悬浮助手"; Filename: "{app}\PoE2LabOverlay.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PoE2LabOverlay.exe"; Description: "立即启动 流放实验室桌面悬浮助手"; Flags: nowait postinstall skipifsilent
