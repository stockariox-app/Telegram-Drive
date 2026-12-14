#requires -Version 7.2
[CmdletBinding()]
param(
 [ValidateSet('Mount','Inventory','Copy','Verify','Check','Compare')][string]$Action='Mount',
 [string[]]$Source, [string]$Folder, [string]$RemoteName, [string]$Restored,
 [ValidatePattern('^[A-Z]$')][string]$Letter='T'
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$local=if($IsWindows){$env:LOCALAPPDATA}else{[Environment]::GetFolderPath('LocalApplicationData')}
$root=Join-Path $local 'DriveLocal'
[void][IO.Directory]::CreateDirectory($root)
$journal=Join-Path $root 'events.jsonl'
function Save-Event([string]$Id,[string]$Status,[long]$Bytes) {
 $row=[ordered]@{id=$Id;status=$Status;bytes=$Bytes;utc=[datetime]::UtcNow.ToString('o')}
 [IO.File]::AppendAllText($journal,($row|ConvertTo-Json -Compress)+[Environment]::NewLine)
}
function Assert-Local([string]$InputPath) {
 if($IsWindows){
  if($InputPath -notmatch '^C:\\' -or $InputPath.Substring(2) -match '[:/]|(^|\\)\.{1,2}(\\|$)' -or
     [IO.DriveInfo]::new('C').DriveType -ne 'Fixed'){throw 'Se requiere una ruta local absoluta de C.'}
 }elseif(!$InputPath.StartsWith('/')){throw 'Se requiere ruta absoluta'}
 $cursor=[IO.Path]::GetFullPath($InputPath)
 $parts=[Collections.Generic.Stack[string]]::new()
 while($cursor){
  $parts.Push($cursor)
  $cursor=[IO.Path]::GetDirectoryName($cursor)
 }
 foreach($part in $parts){
  if([int][IO.File]::GetAttributes($part) -band 0x441400){throw 'Enlace o elemento sin conexión'}
 }
}
function SourceFile([string]$Path) {
 Assert-Local $Path
 $f=Get-Item -LiteralPath $Path -Force
 if ($f -isnot [IO.FileInfo] -or $f.FullName -match '^(?i:D:|\\)' -or
     ($f.Attributes -band ([IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Offline))) {
    throw 'Use un archivo local disponible, sin enlaces, fuera de D: y de rutas de red.'
 }
 return $f
}
if($Action -eq 'Inventory'){
 if(!$Source){$Source=@((Join-Path $HOME 'Downloads'),(Join-Path $HOME 'Videos'))}
 $items=foreach($dir in $Source){
  try{Assert-Local $dir}catch{continue}
  $d=Get-Item -LiteralPath $dir -ErrorAction SilentlyContinue
  if(!$d -or !$d.PSIsContainer -or $d.FullName -match '^(?i:D:|\\)' -or ($d.Attributes -band 1024)){continue}
  Get-ChildItem -LiteralPath $d.FullName -File | Where-Object {
    $_.Extension -in '.mov','.mkv','.mp4','.avi','.m4v','.webm' -and !($_.Attributes -band 5120)
  }
 }
 $sorted=@($items|Sort-Object FullName -Unique|Sort-Object Length -Descending)
 $sorted|Select-Object -First 25 FullName,@{n='MiB';e={[math]::Round($_.Length/1MB,1)}},@{n='Ruta';e={if($_.Length -gt 500MB){'App'}else{'Piloto'}}}|Format-Table -Wrap
 $sum=0L;foreach($i in $sorted){$sum+=$i.Length}
 Save-Event 'inventory' 'CANDIDATE' $sum
 Write-Host "Videos visibles en el primer nivel: $($sorted.Count). Bytes lógicos: $sum. Ningún archivo movido."
 return
}
if($Action -eq 'Compare'){
 if(!$Source -or $Source.Count -ne 1 -or !$Restored){throw 'Seleccione un original y una restauración independiente.'}
 $a=SourceFile $Source[0]
 $b=SourceFile $Restored
 if($a.FullName -eq $b.FullName -or $a.Length -le 0){throw 'Se requieren dos rutas distintas y un original no vacío.'}
 $ha=(Get-FileHash -LiteralPath $a.FullName -Algorithm SHA256).Hash
 $hb=(Get-FileHash -LiteralPath $b.FullName -Algorithm SHA256).Hash
 if($ha -ne $hb){throw 'Los archivos difieren. Conserve ambos.'}
 Write-Host "Ambas rutas tienen el mismo SHA-256 ($ha). Compruebe que la segunda copia se recuperó de Telegram."
 return
}
if($Action -eq 'Mount'){
 if($Letter -eq 'D'){throw 'Unidad excluida'}
 if(!$IsWindows){throw 'Montaje disponible únicamente en Windows.'}
 if(Get-PSDrive -Name $Letter -ErrorAction SilentlyContinue){throw 'Letra ocupada. No se cambió la unidad.'}
 if(!(Get-Service WebClient -ErrorAction SilentlyContinue)){throw 'WebClient no disponible. Conserve la ubicación existente.'}
}
if([Console]::IsInputRedirected){
 $url=[Console]::ReadLine()
}else{
 $secret=Read-Host 'Pegue en esta ventana el enlace local completo WebDAV (oculto)' -AsSecureString
$url=[Net.NetworkCredential]::new('', $secret).Password.Trim()
$secret.Dispose()
}
if($url -cnotmatch '^http://127\.0\.0\.1:([0-9]{4,5})/dav/([0-9a-f]{64})/?$'){throw 'Enlace rechazado. Use el enlace WebDAV local de Telegram Drive.'}
$port=[int]$Matches[1]; $token=$Matches[2]; $Matches=$null
if($port -lt 1024 -or $port -gt 65535){throw 'Puerto incorrecto'}
$base=$url.TrimEnd('/')+'/'
$handler=[Net.Http.HttpClientHandler]::new()
$handler.UseProxy=$false; $handler.AllowAutoRedirect=$false; $handler.UseCookies=$false
$client=[Net.Http.HttpClient]::new($handler)
$client.Timeout=[TimeSpan]::FromMinutes(60)
function Request([string]$Method,[string]$Target,[IO.Stream]$Body=$null){
 $q=[Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::new($Method),$Target)
 if($Method -eq 'PROPFIND'){$q.Headers.Add('Depth','0')}
 if($Method -eq 'PUT'){
  $q.Headers.Add('If-None-Match','*')
  $q.Content=[Net.Http.StreamContent]::new($Body)
  $q.Content.Headers.ContentLength=$Body.Length
 }
 try{return $client.SendAsync($q,[Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()}
 finally{$q.Dispose()}
}
function Probe([string]$Target){
 $res=Request 'PROPFIND' $Target
 try{return [int]$res.StatusCode}finally{$res.Dispose()}
}
function Segment([string]$Name){
 if([string]::IsNullOrWhiteSpace($Name) -or $Name -in '.','..' -or $Name -match '[\\/\x00-\x1F]'){throw 'Nombre no admitido'}
 return [uri]::EscapeDataString($Name)
}
$stage='Conexión WebDAV';$lock=$null
try{
 if((Probe $base) -ne 207){throw 'WebDAV'}
 if($Action -eq 'Check'){Write-Host 'WebDAV local responde. Sin cambios.';return}
 if($Action -eq 'Mount'){
  $stage='Montaje. Compruebe WebClient y la letra elegida'
  $unc="\\127.0.0.1@$port\DavWWWRoot\dav\$token"
  $network=New-Object -ComObject WScript.Network
  $network.MapNetworkDrive("${Letter}:",$unc,$false)
  $stage='Comprobación tras montaje. Revise Este equipo'
  if(!(Test-Path -LiteralPath "${Letter}:\")){throw 'No accesible'}
  Write-Host "Unidad ${Letter}: disponible en esta sesión. No comparta su ruta de red."
  return
 }
 $stage='Selección. Indique entre uno y cinco archivos y una carpeta remota existente'
 if(!$Source -or $Source.Count -gt 5 -or !$Folder -or ($RemoteName -and $Source.Count -ne 1)){throw 'Selección'}
 $lock=[IO.File]::Open((Join-Path $root 'run.lock'),'OpenOrCreate','ReadWrite','None')
 $dest=$base+(Segment $Folder)+'/'
 if((Probe $dest) -ne 207){throw 'Carpeta'}
 foreach($path in $Source){
  $stage='Archivo no disponible o no apto para el piloto'
  $f=SourceFile $path
  if($f.Length -le 0 -or $f.Length -gt 1GB){throw 'Tamaño'}
  $name=if($RemoteName){$RemoteName}else{$f.Name}
  $target=$dest+(Segment $name)
  $stream=[IO.File]::Open($f.FullName,'Open','Read','Read')
  $pending=$false
  try{
   $digest=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream))
   $stream.Position=0
   $id=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes("$digest|$Folder|$name")))
   $status=Probe $target
   if($status -eq 404 -and $Action -eq 'Copy'){
    if(Test-Path -LiteralPath $journal){
     $prior=Get-Content -LiteralPath $journal | ForEach-Object {$_|ConvertFrom-Json} | Where-Object id -eq $id | Select-Object -Last 1
     if($prior){$stage='Operación incierta. Revise el destino y use Verify';throw 'Pendiente'}
    }
    $stage='Copia sin confirmar. Revise Telegram y use Verify antes de repetir'
    if($IsWindows -and (Get-PSDrive C).Free -lt (12GB+2*$f.Length)){ $stage='Espacio insuficiente para la caché';throw 'Disco'}
    Save-Event $id 'UNCERTAIN' $f.Length
    $pending=$true
    $r=Request 'PUT' $target $stream
    try{if(!$r.IsSuccessStatusCode){throw 'PUT'}}finally{$r.Dispose()}
   }elseif($status -ne 207){$stage='Archivo no encontrado o inaccesible';throw 'Destino'}
   $stage='No se pudo verificar el destino. Conserve el original y use Verify'
   $r=Request 'GET' $target
   try{
    if([int]$r.StatusCode -ne 200){throw 'GET'}
    $data=$r.Content.ReadAsStream()
    $remote=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($data))
   }finally{$r.Dispose()}
   if($remote -ne $digest){Save-Event $id 'MISMATCH' $f.Length; $stage='SHA-256 diferente. No se reemplazó el destino';throw 'Hash'}
   if($pending -and (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash -ne $digest){throw 'Cambio local'}
   Save-Event $id 'VERIFIED' $f.Length
   Write-Host "SHA-256 coincide: ($($f.Length) bytes). Original conservado."
  }finally{$stream.Dispose()}
 }
} catch {throw "Proceso detenido. $stage. No se ha solicitado eliminar ningún original."}
finally{if($lock){$lock.Dispose()};$client.Dispose()}
