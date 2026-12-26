; Instalador do JustiPDF para Windows. Instala só para o usuário, sem pedir administrador.
; Preferências e recentes ficam em .justipdf, na pasta do usuário, e não são tocados.
; Montado por ferramentas/empacotar.py: /DVersao /DNumero /DOrigem /DSaida
[Setup]
AppId={{3E70AEA5-5554-43D6-84F3-C1939B3015FC}
AppName=JustiPDF
AppVersion={#Versao}
AppPublisher=RODSOFT
AppPublisherURL=https://rodsoft.com.br/produto/justipdf
AppSupportURL=https://rodsoft.com.br/suporte.php
DefaultDirName={localappdata}\Programs\JustiPDF
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Saida}
OutputBaseFilename=JustiPDF-Windows-Setup
SetupIconFile=..\icones\justipdf.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes
UninstallDisplayName=JustiPDF
UninstallDisplayIcon={app}\JustiPDF.exe
VersionInfoVersion={#Numero}
VersionInfoProductName=JustiPDF
VersionInfoCompany=RODSOFT

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar atalho na área de trabalho"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Origem}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\JustiPDF"; Filename: "{app}\JustiPDF.exe"; WorkingDir: "{app}"; AppUserModelID: "Niehues.JustiPDF"
Name: "{autodesktop}\JustiPDF"; Filename: "{app}\JustiPDF.exe"; WorkingDir: "{app}"; AppUserModelID: "Niehues.JustiPDF"; Tasks: atalho

[Registry]
; Aparece em "Abrir com". O programa padrão quem escolhe é a pessoa.
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento"; ValueType: string; ValueData: "Documento PDF"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\DefaultIcon"; ValueType: string; ValueData: "{app}\JustiPDF.exe,0"
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "JustiPDF"
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\JustiPDF.exe,0"
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\Application"; ValueType: string; ValueName: "AppUserModelID"; ValueData: "Niehues.JustiPDF"
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\shell\open"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "JustiPDF"
Root: HKCU; Subkey: "Software\Classes\JustiPDF.Documento\shell\open\command"; ValueType: string; ValueData: """{app}\JustiPDF.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "JustiPDF.Documento"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\JustiPDF"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\JustiPDF\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "JustiPDF"
Root: HKCU; Subkey: "Software\JustiPDF\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Leitor de PDF"
Root: HKCU; Subkey: "Software\JustiPDF\Capabilities\FileAssociations"; ValueType: string; ValueName: ".pdf"; ValueData: "JustiPDF.Documento"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "JustiPDF"; ValueData: "Software\JustiPDF\Capabilities"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\JustiPDF.exe"; Description: "Abrir o JustiPDF"; Flags: nowait postinstall skipifsilent
Filename: "{app}\JustiPDF.exe"; Flags: nowait; Check: Reabrir

[Code]
function OpenProcess(Acesso: LongWord; Herda: Boolean; Pid: LongWord): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(H: THandle; Ms: LongWord): LongWord;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(H: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function PidDoPrograma: Integer;
begin
  Result := StrToIntDef(ExpandConstant('{param:ESPERAR|0}'), 0);
end;

function Reabrir: Boolean;
begin
  Result := (PidDoPrograma > 0) and (ExpandConstant('{param:NAOABRIR|0}') = '0');
end;

{ Na atualização o próprio programa passa o seu número, e o instalador espera ele fechar. }
function InitializeSetup: Boolean;
var
  H: THandle;
begin
  Result := True;
  if PidDoPrograma > 0 then begin
    H := OpenProcess($00100000, False, PidDoPrograma);
    if H <> 0 then begin
      Result := WaitForSingleObject(H, 120000) = 0;
      CloseHandle(H);
      if not Result then
        SuppressibleMsgBox('O JustiPDF ainda está aberto. Feche o programa e tente de novo.', mbError, MB_OK, IDOK);
    end;
  end;
end;
