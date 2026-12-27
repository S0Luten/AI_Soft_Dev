#ifndef StudioVersion
  #error StudioVersion must be passed by build_installer.ps1
#endif

[Setup]
AppId={{640EC688-BA48-4697-AAE7-1AC2BB866543}
AppName=Local AI Studio
AppVersion={#StudioVersion}
AppPublisher=Local AI Studio
DefaultDirName={localappdata}\Programs\Local AI Studio
DisableDirPage=no
DefaultGroupName=Local AI Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\release
OutputBaseFilename=LocalAIStudio_Setup_v{#StudioVersion}_x64
Compression=lzma2
SolidCompression=yes
LicenseFile=..\LICENSE
UninstallDisplayIcon={app}\LocalAIStudio.exe
SetupIconFile=..\resources\studio.ico
VersionInfoVersion={#StudioVersion}
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\dist\LocalAIStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\MODELS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\scripts\import_hd19.py"; DestDir: "{app}\scripts"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Local AI Studio"; Filename: "{app}\LocalAIStudio.exe"
Name: "{autodesktop}\Local AI Studio"; Filename: "{app}\LocalAIStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LocalAIStudio.exe"; Description: "{cm:LaunchProgram,Local AI Studio}"; Flags: nowait postinstall skipifsilent
