#ifndef ReleaseVersion
  #error ReleaseVersion musi być podany przez build.ps1.
#endif

[Setup]
AppId={{64DF51F9-857D-4D47-8929-B137156E3F8C}
AppName=Calacirya
AppVersion={#ReleaseVersion}
AppPublisher=jbhn.pl
AppPublisherURL=https://jbhn.pl/
AppUpdatesURL=https://github.com/jbhn/calacirya/releases
DefaultDirName={autopf}\Calacirya
DefaultGroupName=Calacirya
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.22000
SetupIconFile=..\images\calacirya.ico
UninstallDisplayIcon={app}\Calacirya.exe
LicenseFile=..\build\installer-licenses.txt
OutputDir=..\dist\release
OutputBaseFilename=Calacirya-{#ReleaseVersion}-Windows-x64-Setup
WizardStyle=modern
SolidCompression=yes

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "desktopicon"; Description: "Utwórz skrót na pulpicie"; Flags: unchecked

[Files]
Source: "..\dist\Calacirya\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Calacirya\Calacirya"; Filename: "{app}\Calacirya.exe"
Name: "{autodesktop}\Calacirya"; Filename: "{app}\Calacirya.exe"; Tasks: desktopicon
Name: "{autoprograms}\Calacirya\Instaluj sterownik USB ArgyllCMS"; Filename: "{app}\argyll\usb\ArgyllCMS_install_USB.exe"; WorkingDir: "{app}\argyll\usb"

[Run]
Filename: "{app}\argyll\usb\ArgyllCMS_install_USB.exe"; WorkingDir: "{app}\argyll\usb"; Verb: "runas"; Description: "Uruchom instalator sterownika USB ArgyllCMS (wymaga administratora)"; Flags: shellexec postinstall unchecked skipifsilent
