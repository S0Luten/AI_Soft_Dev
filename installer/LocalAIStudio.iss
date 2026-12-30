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
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchiveExtraction=full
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

function NeedsTextEngine: Boolean;
begin
  Result := not FileExists(ExpandConstant('{app}\engines\llama.cpp\llama-server.exe'));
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

Name: "startertext"; Description: "{cm:StarterText}"; Flags: unchecked

#ifndef WithEngines
Name: "starterimage"; Description: "{cm:StarterImage}"; Flags: unchecked
#endif
Name: "animadeps"; Description: "{cm:AnimaDeps}"; Flags: unchecked

[CustomMessages]
russian.StarterImage=После установки открыть загрузку ComfyUI + Anima (3,31 ГБ, нужно 10 ГБ)
english.StarterImage=Open ComfyUI + Anima downloader after setup (3.31 GB, allow 10 GB)
russian.AnimaDeps=Скачать энкодер и VAE для Anima (около 1,45 ГБ)
english.AnimaDeps=Download the Anima text encoder and VAE (about 1.45 GB)
russian.StarterText=Скачать стартовую модель Qwen 2.5 0.5B и движок для чата (около 520 МБ)
english.StarterText=Download Qwen 2.5 0.5B and the local chat engine (about 520 MB)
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
#ifndef WithEngines
Source: "https://github.com/ggml-org/llama.cpp/releases/download/b13741/llama-b13741-bin-win-cpu-x64.zip"; DestDir: "{app}\engines\llama.cpp"; DestName: "llama-win-cpu-x64.zip"; ExternalSize: 27794963; Hash: "dd28a4ee4d7915d3b41505f4d7319091707874d8fdfe9d1420a238f465793b03"; Tasks: startertext; Check: NeedsTextEngine; Flags: external download extractarchive ignoreversion recursesubdirs createallsubdirs onlyifdoesntexist
Source: "..\dist\LocalAIStudio\_internal\PySide6\MSVCP140*.dll"; DestDir: "{app}\engines\llama.cpp"; Tasks: startertext; Flags: onlyifdoesntexist
Source: "..\dist\LocalAIStudio\_internal\VCRUNTIME140*.dll"; DestDir: "{app}\engines\llama.cpp"; Tasks: startertext; Flags: onlyifdoesntexist
#endif
Source: "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf"; DestDir: "{app}\models\gguf"; DestName: "qwen2.5-0.5b-instruct-q4_k_m.gguf"; ExternalSize: 491400032; Hash: "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"; Tasks: startertext; Flags: external download ignoreversion onlyifdoesntexist uninsneveruninstall
Source: "..\docs\START.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\INSTALL.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\dist\LocalAIStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\GRAPHICS.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\MODELS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\scripts\import_hd19.py"; DestDir: "{app}\scripts"; Flags: ignoreversion

Source: "..\scripts\detail_mask.py"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\Export-Studio.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\docs\TAGS.ru.md"; DestDir: "{app}\docs"; Flags: ignoreversion

Source: "..\installer\Setup-Images.cmd"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\Sad0Loje SoftDev - ComfyUI + Anima"; Filename: "{app}\LocalAIStudio.exe"; Parameters: "--components images"; Check: not IsPortable
Name: "{autoprograms}\Sad0Loje SoftDev - Models"; Filename: "{app}\models"; Check: not IsPortable
Name: "{autoprograms}\Sad0Loje SoftDev - {cm:Guide}"; Filename: "{app}\START.html"; Check: not IsPortable
Name: "{autoprograms}\Sad0Loje SoftDev"; Filename: "{app}\LocalAIStudio.exe"; Check: not IsPortable
Name: "{autodesktop}\Sad0Loje SoftDev"; Filename: "{app}\LocalAIStudio.exe"; Tasks: desktopicon; Check: not IsPortable

[Run]
#ifndef WithEngines
Filename: "{app}\LocalAIStudio.exe"; Parameters: "--components images"; Tasks: starterimage; Flags: nowait runasoriginaluser skipifsilent
Filename: "{app}\LocalAIStudio.exe"; Parameters: "--components anima"; Tasks: animadeps and not starterimage; Flags: nowait runasoriginaluser skipifsilent
#else
Filename: "{app}\LocalAIStudio.exe"; Parameters: "--components anima"; Tasks: animadeps; Flags: nowait runasoriginaluser skipifsilent
#endif
Filename: "{app}\START.html"; Description: "{cm:Guide}"; Flags: shellexec nowait postinstall skipifsilent unchecked
Filename: "{app}\LocalAIStudio.exe"; Description: "{cm:LaunchProgram,Sad0Loje SoftDev}"; Flags: nowait postinstall skipifsilent unchecked
