; Instalador de MC Gestor (Inno Setup 6).
; Lo genera automáticamente GitHub Actions (ver .github/workflows/instalador.yml).
; No hace falta Python en la PC donde se instala: el .exe ya trae todo adentro.

#define MiApp "MC Gestor"
#ifndef MiVersion
#define MiVersion "1.2.6"
#endif
#define MiExe "MC Gestor.exe"

[Setup]
AppId={{722740CA-1B82-4E56-B889-35C7909A69CF}
AppName={#MiApp}
AppVersion={#MiVersion}
AppPublisher=MC Gestor
DefaultDirName={localappdata}\Programs\{#MiApp}
DefaultGroupName={#MiApp}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=salida
OutputBaseFilename=MC_Gestor_Setup
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\icono.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "dist\MC Gestor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icono.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MiApp}"; Filename: "{app}\{#MiExe}"; IconFilename: "{app}\icono.ico"
Name: "{group}\Desinstalar {#MiApp}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MiApp}"; Filename: "{app}\{#MiExe}"; IconFilename: "{app}\icono.ico"; Tasks: escritorio

[Run]
Filename: "{app}\{#MiExe}"; Description: "Abrir {#MiApp}"; Flags: nowait postinstall

[UninstallDelete]
; Los datos (lugares, proyectos, listas) están en %USERPROFILE%\.mc_gestor y NO se borran
; al desinstalar, para no perder tu mundo por accidente.
