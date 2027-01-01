; Windows installer for xIRC (Inno Setup 6). Run PyInstaller first.
#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
[Setup]
AppId={{6C1E4E1A-9B5B-4C5E-9B1D-1E2C0A7F1C01}
AppName=xIRC
AppVersion={#AppVersion}
AppPublisher=Luis P. (y2k)
AppCopyright=Copyright (C) 2026 Luis P. (y2k)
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
#ifdef SIGN
; release.yml passes /DSIGN and the "xirc" sign tool when the certificate is in the GitHub secrets
SignTool=xirc
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
en.DesktopIcon=Create a desktop shortcut
es.DesktopIcon=Crear acceso directo en el escritorio
en.UrlHandler=Open irc:// links with xIRC
es.UrlHandler=Abrir enlaces irc:// con xIRC
en.LaunchApp=Start xIRC
es.LaunchApp=Iniciar xIRC
en.PurgeQuestion=Also delete your xIRC settings, chat history, logs and saved passwords?%n%nChoose No to keep them for a future installation.
es.PurgeQuestion=¿Borrar también tu configuración de xIRC, el historial de chat, los registros y las contraseñas guardadas?%n%nElige No para conservarlos para una instalación futura.
fr.DesktopIcon=Créer un raccourci sur le bureau
fr.UrlHandler=Ouvrir les liens irc:// avec xIRC
fr.LaunchApp=Lancer xIRC
fr.PurgeQuestion=Supprimer aussi vos paramètres xIRC, l'historique des discussions, les journaux et les mots de passe enregistrés ?%n%nChoisissez Non pour les conserver pour une future installation.
de.DesktopIcon=Verknüpfung auf dem Desktop erstellen
de.UrlHandler=irc://-Links mit xIRC öffnen
de.LaunchApp=xIRC starten
de.PurgeQuestion=Auch deine xIRC-Einstellungen, den Chatverlauf, die Protokolle und die gespeicherten Passwörter löschen?%n%nWähle Nein, um sie für eine spätere Installation zu behalten.
pt.DesktopIcon=Criar atalho na área de trabalho
pt.UrlHandler=Abrir links irc:// com o xIRC
pt.LaunchApp=Iniciar o xIRC
pt.PurgeQuestion=Apagar também suas configurações do xIRC, o histórico de chat, os registros e as senhas salvas?%n%nEscolha Não para mantê-los para uma instalação futura.
it.DesktopIcon=Crea un collegamento sul desktop
it.UrlHandler=Apri i link irc:// con xIRC
it.LaunchApp=Avvia xIRC
it.PurgeQuestion=Eliminare anche le impostazioni di xIRC, la cronologia delle chat, i registri e le password salvate?%n%nScegli No per conservarli per un'installazione futura.

[Files]
Source: "..\..\dist\xirc\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\xIRC"; Filename: "{app}\xirc.exe"
Name: "{autodesktop}\xIRC"; Filename: "{app}\xirc.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked
Name: "urlhandler"; Description: "{cm:UrlHandler}"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Classes\irc"; ValueType: string; ValueData: "URL:IRC Protocol"; Flags: uninsdeletekey; Tasks: urlhandler
Root: HKCU; Subkey: "Software\Classes\irc"; ValueName: "URL Protocol"; ValueType: string; ValueData: ""; Tasks: urlhandler
Root: HKCU; Subkey: "Software\Classes\irc\shell\open\command"; ValueType: string; ValueData: """{app}\xirc.exe"" ""%1"""; Tasks: urlhandler

[Run]
Filename: "{app}\xirc.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[Code]
// On uninstall, offer to remove the user's data too (xirc.exe --purge: settings, history, logs and the
// passwords saved in the Windows Credential Manager). Silent uninstalls keep the data.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if (CurUninstallStep = usUninstall) and not UninstallSilent then
    if MsgBox(CustomMessage('PurgeQuestion'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      if not Exec(ExpandConstant('{app}\xirc.exe'), '--purge --yes', '', SW_HIDE, ewWaitUntilTerminated, ResultCode)
         or (ResultCode <> 0) then
        MsgBox('xirc.exe --purge failed (' + IntToStr(ResultCode) + ').', mbError, MB_OK);
end;
