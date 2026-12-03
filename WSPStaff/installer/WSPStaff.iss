; Inno Setup script - produces Output\WSP Project Staff Setup <version>.exe
; Per-user install (no administrator rights needed). Keep AppId unchanged forever so updates replace
; the old version cleanly. The database, documents and backups are never touched by install/uninstall.
#define AppName "WSP Project Staff Management System"
#define AppShort "WSP Project Staff"
; build.ps1 passes /DAppVersion=<VERSION from wspstaff\theme.py>
#ifndef AppVersion
  #error Build with build.ps1 (it passes /DAppVersion from wspstaff\theme.py)
#endif
#define AppPublisher "National Water Supply & Drainage Board"
#define AppExe "WSP Project Staff.exe"

[Setup]
AppId={{2F588440-2BEB-4330-849D-8A91524329F5}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\NWSDB\{#AppShort}
DefaultGroupName=NWSDB {#AppShort}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\Output
OutputBaseFilename={#AppShort} Setup {#AppVersion}
SetupIconFile=..\assets\WSPStaff.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
WizardImageFile=..\assets\wizard.bmp
WizardSmallImageFile=..\assets\wizard_small.bmp
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\WSP Project Staff\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppShort}"; Filename: "{app}\{#AppExe}"; Comment: "Project staff, contract extensions and approvals"; AppUserModelID: "NWSDB.WSPStaff.1"
Name: "{group}\Uninstall {#AppShort}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppShort}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon; AppUserModelID: "NWSDB.WSPStaff.1"

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppShort}}"; Flags: nowait postinstall skipifsilent
; automatic update (silent install started by the program with /RELAUNCH): start the new version again.
; A silent install by IT (SCCM / Intune / a script) without /RELAUNCH does not start the program.
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: RelaunchWanted

[UninstallDelete]
; program files only - the staff database, documents, letter formats and backups are kept
Type: filesandordirs; Name: "{app}\_internal"

[Code]
function RelaunchWanted: Boolean;
var
  I: Integer;
begin
  Result := False;
  if WizardSilent then
    for I := 1 to ParamCount do
      if CompareText(ParamStr(I), '/RELAUNCH') = 0 then
        Result := True;
end;
