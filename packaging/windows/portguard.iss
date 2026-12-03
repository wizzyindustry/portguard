; Inno Setup script for PortGuard.
; Build (from the repository root, after PyInstaller):
;   iscc /DAppVersion=0.1.0 packaging\windows\portguard.iss
; Output: dist\PortGuard-Setup-<version>.exe

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "PortGuard"
#define AppExe "portguard.exe"
#define HelperExe "portguard-helper.exe"

[Setup]
; Keep AppId stable forever: it is how Windows recognises upgrades.
AppId={{6F1C3A52-8B7E-4C1D-9E0A-5B2D7C4F8A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=PortGuard contributors
AppPublisherURL=https://github.com/wizzyindustry/portguard
AppSupportURL=https://github.com/wizzyindustry/portguard/issues
AppUpdatesURL=https://github.com/wizzyindustry/portguard/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=PortGuard-Setup-{#AppVersion}
SetupIconFile=..\icons\portguard.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\portguard\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; "Start with Windows" is set by the app per user (HKCU\...\Run\PortGuard).
; This entry only makes sure the uninstaller removes it for the installing user.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "PortGuard"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
; Put every registry value PortGuard changed back exactly as it was, then delete
; %ProgramData%\PortGuard (state, password hash, audit log). The helper deletes
; that folder only after a successful restore: if restoring failed, the recorded
; original values are kept so a reinstall can still restore them.
Filename: "{app}\{#HelperExe}"; Parameters: "restore --force --purge"; Flags: runhidden waituntilterminated; RunOnceId: "PortGuardRestore"
