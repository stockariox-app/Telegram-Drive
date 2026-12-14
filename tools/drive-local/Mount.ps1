#requires -Version 7.2
param([switch]$Unmount)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/LocalPaths.ps1"
. "$PSScriptRoot/LocalDav.ps1"
$dav=Get-PilotDav
$ln=$dav.link
$url=$dav.url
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
