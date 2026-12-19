; ==========================================================
;  NEXUS DECK - installateur Windows (Inno Setup 6.3 ou plus récent)
;  Compilation : companion\build_windows.bat (ou ISCC.exe installer.iss)
;  Entrée : companion\dist\NexusDeck\  ->  Sortie : installer\Output\NexusDeck-Setup.exe
; ==========================================================
#define AppName "NEXUS DECK"
#define AppVersion "1.1.0"
#define AppExe "NexusDeck.exe"

[Setup]
AppId={{12C66BF5-FF9B-470D-8EF7-4B7CEAD0AA08}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=NEXUS DECK
DefaultDirName={autopf}\NEXUS DECK
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=Output
OutputBaseFilename=NexusDeck-Setup
SetupIconFile=..\companion\nexus.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
; Le démarrage automatique n'est activé que si l'utilisateur coche la case (décochée par défaut).
Name: "autostart"; Description: "Démarrer NEXUS DECK automatiquement avec Windows (en arrière-plan)"; GroupDescription: "Options :"; Flags: unchecked
Name: "desktopicon"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Options :"; Flags: unchecked

[Files]
Source: "..\companion\dist\NexusDeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Même clé que l'option « Démarrer avec Windows » du programme (modifiable à tout moment).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "NexusDeck"; ValueData: """{app}\{#AppExe}"" --background"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
; Autorise le compagnon dans le pare-feu Windows, uniquement sur les réseaux « Privés » (Wi-Fi de la maison).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""NEXUS DECK"""; Flags: runhidden; StatusMsg: "Configuration du pare-feu..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""NEXUS DECK"" dir=in action=allow program=""{app}\{#AppExe}"" enable=yes profile=private"; Flags: runhidden
Filename: "{app}\{#AppExe}"; Description: "Lancer NEXUS DECK maintenant"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "KillNexus"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""NEXUS DECK"""; Flags: runhidden; RunOnceId: "DelFirewall"

; Les réglages (boutons, appareils autorisés) restent dans %APPDATA%\NexusDeck
; pour ne rien perdre en cas de réinstallation. Supprime ce dossier pour tout effacer.
