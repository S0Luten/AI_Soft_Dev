#ifndef StudioVersion
  #error StudioVersion must be passed by build_installer.ps1
#endif

[Setup]
AppId={{640EC688-BA48-4697-AAE7-1AC2BB866543}
AppName=Sad0Loje SoftDev
AppVersion={#StudioVersion}
AppPublisher=Sad0Loje SoftDev
AppPublisherURL=https://github.com/S0Luten/AI_Soft_Dev
AppUpdatesURL=https://github.com/S0Luten/AI_Soft_Dev/releases
DefaultDirName={localappdata}\Programs\Sad0Loje SoftDev
DisableDirPage=no
DefaultGroupName=Sad0Loje SoftDev
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
#ifdef WithEngines
OutputDir=..\release\Full
OutputBaseFilename=Sad0Loje_SoftDev_{#StudioVersion}_Setup
Compression=zip/1
DiskSpanning=yes
DiskSliceSize=1900000000
SlicesPerDisk=1
#else
OutputDir=..\release
OutputBaseFilename=LocalAIStudio_Setup_v{#StudioVersion}_x64
Compression=lzma2/fast
SolidCompression=yes
#endif
LicenseFile=..\LICENSE
UninstallDisplayIcon={app}\LocalAIStudio.exe
SetupIconFile=..\resources\studio.ico
VersionInfoVersion={#StudioVersion}
WizardStyle=modern
CloseApplications=yes
Uninstallable=not IsPortable

[Code]
function IsPortable: Boolean;
begin
  Result := ExpandConstant('{param:PORTABLE|0}') = '1';
end;

[Dirs]
Name: "{app}\models\gguf"
#ifdef WithEngines
Name: "{app}\engines\ComfyUI\ComfyUI\custom_nodes"
Name: "{app}\engines\ComfyUI\ComfyUI\models"
#endif
Name: "{app}\models\checkpoints"
Name: "{app}\models\loras"
Name: "{app}\engines"
Name: "{app}\models"
Name: "{app}\studio-data"

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[CustomMessages]
russian.Guide=Открыть инструкцию по установке движков и моделей
english.Guide=Open engine and model setup guide (Russian)

[Files]
Source: "..\docs\MODELS-FIRST.txt"; DestDir: "{app}\models"; Flags: ignoreversion
#ifdef WithEngines
Source: "..\dist\LocalAIStudio\_internal\PySide6\MSVCP140*.dll"; DestDir: "{app}\engines\llama.cpp"; Flags: onlyifdoesntexist
Source: "..\dist\LocalAIStudio\_internal\VCRUNTIME140*.dll"; DestDir: "{app}\engines\llama.cpp"; Flags: onlyifdoesntexist
Source: "..\dist\LocalAIStudio\_internal\PySide6\MSVCP140*.dll"; DestDir: "{app}\engines\ComfyUI\python_embeded"; Flags: onlyifdoesntexist
Source: "..\dist\LocalAIStudio\_internal\VCRUNTIME140*.dll"; DestDir: "{app}\engines\ComfyUI\python_embeded"; Flags: onlyifdoesntexist
Source: "..\engines\llama.cpp\*.dll"; DestDir: "{app}\engines\llama.cpp"; Flags: ignoreversion
Source: "..\engines\llama.cpp\llama-server.exe"; DestDir: "{app}\engines\llama.cpp"; Flags: ignoreversion
Source: "..\engines\llama.cpp\LICENSE*"; DestDir: "{app}\engines\llama.cpp"; Flags: ignoreversion
Source: "..\engines\ComfyUI\python_embeded\*"; DestDir: "{app}\engines\ComfyUI\python_embeded"; Excludes: "__pycache__,*.pyc,*.pyo,*.pdb,*.gguf,*.safetensors,*.log,*.sqlite*,.git,pyvenv.source.cfg,\Scripts\*,\Include\*,\share\*,direct_url.json"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\engines\ComfyUI\ComfyUI\*"; DestDir: "{app}\engines\ComfyUI\ComfyUI"; Excludes: "\.git\*,\.github\*,\.ci\*,\input\*,\output\*,\temp\*,\user\*,\custom_nodes\*,\models\*,\tests\*,\tests-unit\*,__pycache__,*.pyc,*.gguf,*.pt,*.pth,*.safetensors,*.log,*.sqlite*,extra_model_paths.yaml"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
Source: "..\docs\START.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\INSTALL.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\dist\LocalAIStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\GRAPHICS.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\MODELS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\scripts\import_hd19.py"; DestDir: "{app}\scripts"; Flags: ignoreversion

Source: "..\scripts\detail_mask.py"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\Export-Studio.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\docs\TAGS.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Sad0Loje SoftDev - Models"; Filename: "{app}\models"; Check: not IsPortable
Name: "{autoprograms}\Sad0Loje SoftDev - {cm:Guide}"; Filename: "{app}\START.html"; Check: not IsPortable
Name: "{autoprograms}\Sad0Loje SoftDev"; Filename: "{app}\LocalAIStudio.exe"; Check: not IsPortable
Name: "{autodesktop}\Sad0Loje SoftDev"; Filename: "{app}\LocalAIStudio.exe"; Tasks: desktopicon; Check: not IsPortable

[Run]
Filename: "{app}\START.html"; Description: "{cm:Guide}"; Flags: shellexec nowait postinstall skipifsilent unchecked
Filename: "{app}\LocalAIStudio.exe"; Description: "{cm:LaunchProgram,Sad0Loje SoftDev}"; Flags: nowait postinstall skipifsilent
