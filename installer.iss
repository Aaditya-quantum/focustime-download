#define AppName "FocusTime"
#define AppVersion "1.2.0"
#define AppPublisher "Aaditya Shriwash"
#define AppExeName "FocusTime.exe"

[Setup]
AppId={{88C1F40B-7E11-4E39-A909-4A7E390F0A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\FocusTime
DefaultGroupName=FocusTime
UninstallDisplayIcon={app}\{#AppExeName}
OutputDir=installer-output
OutputBaseFilename=FocusTime-Setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
WizardStyle=modern
SetupIconFile=FocusTime.ico

[Files]
Source: "dist\FocusTime\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\FocusTime"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autoprograms}\FocusTime"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch FocusTime"; Flags: postinstall nowait skipifsilent
