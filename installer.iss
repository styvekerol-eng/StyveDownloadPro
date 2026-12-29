[Setup]
AppName=StyveDownloadPro
AppVersion=1.0.0
DefaultDirName={autopf}\StyveDownloadPro
PrivilegesRequired=lowest
OutputDir=sortie
OutputBaseFilename=StyveDownloadPro-Setup
[Files]
Source: "build\windows\*"; DestDir: "{app}"; Flags: recursesubdirs
[Icons]
Name: "{autoprograms}\StyveDownloadPro"; Filename: "{app}\styvedownloadpro.exe"
Name: "{autodesktop}\StyveDownloadPro"; Filename: "{app}\styvedownloadpro.exe"
