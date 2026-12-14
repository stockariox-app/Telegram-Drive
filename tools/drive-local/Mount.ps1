#requires -Version 7.2
param([switch]$Unmount)
$ErrorActionPreference='Stop'
$ln=(New-Object -ComObject WScript.Shell).CreateShortcut("$env:APPDATA\Microsoft\Windows\Network Shortcuts\jumaDrive\target.lnk").TargetPath
if($ln -cnotmatch '^\\\\127\.0\.0\.1@8551\\DavWWWRoot\\dav\\([a-f0-9]{64})\\?$'){throw 'Formato'}
$key=$Matches[1]
$url="http://127.0.0.1:8551/dav/$key/"

$net=New-Object -ComObject WScript.Network
$maps=$net.EnumNetworkDrives()
for($i=0;$i -lt $maps.Count();$i+=2){
 if($maps.Item($i) -eq 'T:'){
  if($maps.Item($i+1) -cne $ln -and $maps.Item($i+1) -cne $ln.Replace('\DavWWWRoot','')){throw 'Unidad ajena'}
  if($Unmount){try{$net.RemoveNetworkDrive('T:',$false,$true)}catch{throw 'Unidad en uso'};return}
  if(![IO.Directory]::Exists('T:\')){throw 'T: desconectada'}
  'T: conectada';return
 }
}
if($Unmount){return}
if((Get-PSDrive T -ErrorAction Ignore) -or (Test-Path HKCU:\Network\T)){throw 'T: reservada'}
$cfg=Get-Content "$env:APPDATA/com.cameronamer.telegramdrive/webdav_settings.json" -Raw | ConvertFrom-Json
$proc=Get-Process -Id (Get-NetTCPConnection -State Listen -LocalPort 8551 -LocalAddress 127.0.0.1).OwningProcess
if($proc.Path -ne "$env:LOCALAPPDATA\Telegram Drive\app.exe" -or $cfg.token_hash -ne [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::ASCII.GetBytes($key)))){throw 'Servicio o enlace distinto'}
$handler=[Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect=$false
$handler.UseProxy=$false
$c=[Net.Http.HttpClient]::new($handler)

try{
 $q=[Net.Http.HttpRequestMessage]::new('PROPFIND',$url)
 $q.Headers.Add('Depth','0')
 if([int]$c.Send($q).StatusCode -ne 207){throw 'DAV'}
 $net.MapNetworkDrive('T:',$ln,$true)
 if(![IO.Directory]::Exists('T:\')){throw 'Lectura'}
 'T: montada'
}catch{throw 'Error de montaje nativo'}finally{$c.Dispose()}

