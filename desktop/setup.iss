[Setup]
AppId=Tablerond.Desktop
AppName=Tablerond
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\Tablerond
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=no
OutputDir=..\out\stage
OutputBaseFilename=Tablerond-{#Version}-Windows-x64-Setup
SetupIconFile=Tablerond.ico
UninstallDisplayIcon={app}\Tablerond.exe
WizardStyle=modern
Compression=lzma2
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\out\stage\Tablerond.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\out\notices.txt"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\Tablerond"; Filename: "{app}\Tablerond.exe"; WorkingDir: "{app}"; AppUserModelID: "Tablerond.Desktop"
Name: "{autodesktop}\Tablerond"; Filename: "{app}\Tablerond.exe"; WorkingDir: "{app}"; Tasks: desktopicon; AppUserModelID: "Tablerond.Desktop"

[Run]
Filename: "{app}\Tablerond.exe"; Description: "{cm:LaunchProgram,Tablerond}"; Flags: nowait postinstall skipifsilent
