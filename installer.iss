; Installatieprogramma voor Nieuws voor Iedereen (Inno Setup 6, gratis: https://jrsoftware.org/isinfo.php)
; Wordt vanzelf gemaakt door maak_exe.bat als Inno Setup op de computer staat.

#define AppNaam "Nieuws voor Iedereen"
#define AppVersie "10.1"
#define AppExe "NieuwsVoorIedereen.exe"

[Setup]
AppId={{8C1E2A4B-5D6F-4A3B-9C2D-1E0F7A6B5C4D}
AppName={#AppNaam}
AppVersion={#AppVersie}
AppVerName={#AppNaam} {#AppVersie}
DefaultDirName={localappdata}\Programs\NieuwsVoorIedereen
DefaultGroupName={#AppNaam}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=NieuwsVoorIedereen-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=logo.ico
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppNaam}

[Languages]
Name: "nederlands"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "bureaublad"; Description: "Een snelkoppeling op het bureaublad zetten"; GroupDescription: "Extra:"
Name: "opstarten"; Description: "De app vanzelf starten als de computer aangaat"; GroupDescription: "Extra:"; Flags: unchecked

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppNaam}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppNaam}"; Filename: "{app}\{#AppExe}"; Tasks: bureaublad
Name: "{userstartup}\{#AppNaam}"; Filename: "{app}\{#AppExe}"; Tasks: opstarten

[Run]
; Na een gewone installatie: vragen of de app nu moet starten
Filename: "{app}\{#AppExe}"; Description: "{#AppNaam} nu openen"; Flags: nowait postinstall skipifsilent
; Na een automatische update (stil): de app meteen weer openen
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent
