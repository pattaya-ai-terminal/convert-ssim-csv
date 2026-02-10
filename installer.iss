[Setup]
AppName=SSIM CSV Converter
AppVersion=1.0.0
DefaultDirName={autopf}\SSIM CSV Converter
DefaultGroupName=SSIM CSV Converter
OutputDir=dist_installer
OutputBaseFilename=SSIM-CSV-Converter-Setup
Compression=lzma
SolidCompression=yes

[Files]
Source: "dist\SSIM CSV Converter\*"; DestDir: "{app}"; Flags: recursesubdirs

[Icons]
Name: "{group}\SSIM CSV Converter"; Filename: "{app}\SSIM CSV Converter.exe"

[Run]
Filename: "{app}\SSIM CSV Converter.exe"; Description: "Launch SSIM CSV Converter"; Flags: nowait postinstall skipifsilent
