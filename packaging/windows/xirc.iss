; Instalador de Windows para xIRC (Inno Setup 6). Requiere haber ejecutado PyInstaller antes.
#define AppVersion "1.0.0"
[Setup]
AppId={{6C1E4E1A-9B5B-4C5E-9B1D-1E2C0A7F1C01}
AppName=xIRC
AppVersion={#AppVersion}
AppPublisher=xIRC contributors
DefaultDirName={autopf}\xIRC
DefaultGroupName=xIRC
OutputDir=..\..\dist
OutputBaseFilename=xIRC-{#AppVersion}-setup
SetupIconFile=..\icons\xirc.ico
Compression=lzma2
SolidCompression=yes
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\..\LICENSE
WizardStyle=modern

[Files]
Source: "..\..\dist\xirc\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\xIRC"; Filename: "{app}\xirc.exe"
Name: "{autodesktop}\xIRC"; Filename: "{app}\xirc.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked
Name: "urlhandler"; Description: "Abrir enlaces irc:// con xIRC"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Classes\irc"; ValueType: string; ValueData: "URL:IRC Protocol"; Flags: uninsdeletekey; Tasks: urlhandler
Root: HKCU; Subkey: "Software\Classes\irc"; ValueName: "URL Protocol"; ValueType: string; ValueData: ""; Tasks: urlhandler
Root: HKCU; Subkey: "Software\Classes\irc\shell\open\command"; ValueType: string; ValueData: """{app}\xirc.exe"" ""%1"""; Tasks: urlhandler

[Run]
Filename: "{app}\xirc.exe"; Description: "Iniciar xIRC"; Flags: nowait postinstall skipifsilent
