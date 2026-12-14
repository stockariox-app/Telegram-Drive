#requires -Version 7.2
[CmdletBinding()]
param(
 [ValidateSet('Mount','Unmount','Inventory','Copy','Verify','Check','Compare')][string]$Action='Check',
 [string[]]$Source, [string]$Folder, [string]$RemoteName, [string]$Restored,
 [switch]$JumaDrive,
 [ValidateSet('T')][string]$Letter='T',
 [ValidatePattern('^[a-zA-Z0-9_-]{3,32}$')][string]$Account,
 [ValidateRange(10,1024)][int]$ReserveGiB=10
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
. "$PSScriptRoot/LocalPaths.ps1"
function Hash-Text([string]$Text){
 return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($Text)))
}
function Save-Event($Row){
 $Row.utc=[datetime]::UtcNow.ToString('o')
 $payload=[Text.Encoding]::UTF8.GetBytes(($Row|ConvertTo-Json -Compress)+[Environment]::NewLine)
 $out=[IO.File]::Open((Get-StatePath $root 'events.jsonl'),'Append','Write','Read')
 try{$out.Write($payload,0,$payload.Length);$out.Flush($true)}finally{$out.Dispose()}
}
function Read-State {
 $state=@{latest=@{};up=0L;down=0L}
 $journal=Get-StatePath $root 'events.jsonl'
 if([IO.File]::Exists($journal)){
  foreach($line in [IO.File]::ReadLines($journal)){
   $row=ConvertFrom-Json -InputObject $line -AsHashtable
   if(!$row -or $row.id -cnotmatch '^(inventory|[A-F0-9]{64})$' -or
      $row.status -cnotin 'CANDIDATE','MATCHED','VERIFIED','UNCERTAIN','MISMATCH','READING' -or
      $row.bytes -isnot [long] -or $row.bytes -lt 0){throw 'Diario inválido.'}
   if(($row.id -eq 'inventory') -ne ($row.status -eq 'CANDIDATE')){throw 'Diario inválido.'}
   if($row.status -in 'READING','MATCHED' -and $row['v'] -ne 2){throw 'Versión inválida.'}
   if($row.status -eq 'MATCHED' -and $row.recovered -ne $row.digest){throw 'Resumen incoherente.'}
   if($row.status -in 'UNCERTAIN','READING','MATCHED','MISMATCH' -and $row['v'] -eq 2){
    foreach($field in 'account','destination','digest'){
     if($row[$field] -cnotmatch '^[A-F0-9]{64}$'){throw 'Diario incompleto.'}
    }
    if($row.id -ne (Hash-Text "$($row.account)|$($row.destination)")){throw 'Identidad incoherente.'}
   }
   if($row.status -eq 'UNCERTAIN'){$state.up+=$row.bytes}
   if($row.status -eq 'READING'){$state.down+=$row.bytes}
   $state.latest[$row.id]=$row
  }
 }
 if($IsWindows){
  # Include earlier traffic from clients outside the journal, even across a weekly rollover.
  $state.up+=2MB
  $state.down+=1700MB
 }
 return $state
}
function Assert-Space([long]$Bytes){
 if($IsWindows -and [IO.DriveInfo]::new('C:\').AvailableFreeSpace -lt ($ReserveGiB*1GB+$Bytes)){
  throw 'Margen de disco insuficiente.'
 }
}
function Open-State {
 $privateRoot=Get-DriveRoot
 $mutex=[IO.File]::Open((Get-StatePath $privateRoot 'run.lock'),'OpenOrCreate','ReadWrite','None')
 return @{root=$privateRoot;lock=$mutex}
}
if($Action -eq 'Inventory'){
 if(!$Source){$Source=@([IO.Path]::Combine($HOME,'Downloads'),[IO.Path]::Combine($HOME,'Videos'))}
 $items=foreach($dir in $Source){
  $d=Assert-LocalPath $dir -Directory
  if($d -match '(?i)[\\/](AppData|Windows|Program Files( \(x86\))?|ProgramData|\.ssh|\.aws|\.gnupg|\.git)([\\/]|$)'){throw 'Directorio excluido.'}
  Get-ChildItem -LiteralPath $d -File | Where-Object {
   $_.Extension -in '.mov','.mkv','.mp4','.avi','.m4v','.webm' -and !($_.Attributes -band 0x441400) -and !$_.LinkType
  }
 }
 $sorted=@($items|Sort-Object FullName -Unique)
 $sum=0L;foreach($i in $sorted){$sum+=$i.Length}
 $session=Open-State
 try{
  $root=$session.root
  [void](Read-State)
  Save-Event ([ordered]@{id='inventory';status='CANDIDATE';bytes=$sum;count=$sorted.Count})
 }finally{$session.lock.Dispose()}
 Write-Host "Videos locales visibles en el primer nivel: $($sorted.Count). Bytes lógicos: $sum. Ningún archivo movido."
 return
}
if($Action -eq 'Compare'){
 if(!$Source -or $Source.Count -ne 1 -or !$Restored){throw 'Seleccione un original y una restauración independiente.'}
 $a=Get-RegularFile $Source[0]
 $b=Get-RegularFile $Restored
 if($a.FullName -eq $b.FullName -or $a.Length -le 0){throw 'Se requieren dos archivos distintos.'}
 if((Get-FileHash -LiteralPath $a.FullName).Hash -ne (Get-FileHash -LiteralPath $b.FullName).Hash){
  throw 'Los archivos difieren. Conserve ambos.'
 }
 Write-Host 'SHA-256 coincide. Se requiere evidencia independiente de recuperación desde Telegram.'
 return
}
if($Action -in 'Mount','Unmount'){
 if(!$IsWindows){throw 'Montaje disponible únicamente en Windows.'}
 if(!(Get-Service WebClient -ErrorAction SilentlyContinue)){throw 'WebClient no disponible. Conserve la ubicación existente.'}
}
if($Action -in 'Copy','Verify' -and (!$Account -or !$Source -or $Source.Count -gt 5 -or !$Folder -or ($RemoteName -and $Source.Count -ne 1))){
 throw 'Indique alias de cuenta, carpeta y entre uno y cinco archivos. Un nombre personalizado requiere un solo archivo.'
}
if($IsWindows -and $JumaDrive){
 . "$PSScriptRoot/LocalDav.ps1"
 $url=(Get-PilotDav).url
}elseif($IsWindows -and [Console]::IsInputRedirected){throw 'Use una terminal local interactiva para el enlace privado.'}
elseif([Console]::IsInputRedirected){
 $url=[Console]::ReadLine()
}else{
 $secret=Read-Host 'Pegue en esta ventana el enlace local completo WebDAV (oculto)' -AsSecureString
$url=[Net.NetworkCredential]::new('', $secret).Password.Trim()
$secret.Dispose()
}
if($url -cnotmatch '^http://127\.0\.0\.1:([0-9]{4,5})/dav/([0-9a-f]{64})/?$'){throw 'Enlace rechazado. Use el enlace WebDAV local de Telegram Drive.'}
$port=[int]$Matches[1]; $token=$Matches[2]; $Matches=$null
if($port -lt 1024 -or $port -gt 65535){throw 'Puerto incorrecto'}
if($IsWindows -and $Action -ne 'Unmount'){
 . "$PSScriptRoot/LocalDav.ps1"
 if($url.TrimEnd('/') -cne (Get-PilotDav).url.TrimEnd('/')){throw 'Enlace no verificado'}
 $listeners=@(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $port)
 if($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1'){throw 'El puerto no es local y exclusivo.'}
}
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
 if($Name.Length -gt 240 -or $Name -match '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(\.|$)' -or
    [string]::IsNullOrWhiteSpace($Name) -or $Name -ne $Name.Trim() -or $Name -match '[. ]$|[\\/:*?"<>|\x00-\x1F]|\.td(part(\.json)?|enc)$|^TDMP1(_PART)?$'){throw 'Nombre no admitido'}
 return [uri]::EscapeDataString($Name.Normalize())
}
$stage='Conexión WebDAV';$session=$null
try{
 if($Action -in 'Mount','Unmount'){
  $stage='Montaje. Conserve la ubicación anterior'
  $unc="\\127.0.0.1@$port\DavWWWRoot\dav\$token"
  $network=New-Object -ComObject WScript.Network
  $drives=$network.EnumNetworkDrives()
  $matched=$false
  for($i=0;$i -lt $drives.Count();$i+=2){
   if($drives.Item($i) -eq 'T:'){
    if($drives.Item($i+1).TrimEnd('\') -cnotin @($unc,$unc.Replace('\DavWWWRoot',''))){throw 'Unidad ocupada'}
    $matched=$true
   }
  }
  if($Action -eq 'Unmount'){
   if(!$matched){throw 'Destino no confirmado'}
   $network.RemoveNetworkDrive('T:',$false,$false)
   Write-Host 'Se solicitó desconectar T: sin forzar el cierre de archivos.'
   return
  }
  if(!$matched -and ((Get-PSDrive -Name T -ErrorAction SilentlyContinue) -or [Environment]::GetLogicalDrives() -contains 'T:\')){
   throw 'Letra ocupada'
  }
 }
 if((Probe $base) -ne 207){throw 'WebDAV'}
 if($Action -eq 'Check'){Write-Host 'WebDAV local responde. Sin cambios.';return}
 if($Action -eq 'Mount'){
  if(!$matched){$network.MapNetworkDrive('T:',$unc,$false)}
  $stage='Comprobación de lectura tras montaje. Revise Este equipo'
  if(!(Test-Path -LiteralPath 'T:\' -PathType Container)){throw 'No accesible'}
  [void](Get-ChildItem -LiteralPath 'T:\' -ErrorAction Stop | Select-Object -First 1)
  Write-Host 'T: accesible en esta sesión. No comparta su ruta de red.'
  return
 }
 $stage='Selección o registro privado no disponible'
 $accountKey=Hash-Text $Account.ToUpperInvariant()
 $dest=$base+(Segment $Folder)+'/'
 $session=Open-State
 $root=$session.root
 if((Probe $dest) -ne 207){throw 'Carpeta'}
 foreach($path in $Source){
  $stage='Archivo no apto, protegido o fuera del límite del piloto'
  if($IsWindows -and $Action -eq 'Copy'){
   $synthetic=[IO.Path]::Combine($root,'Synthetic')
   if([IO.Path]::GetDirectoryName($path) -ine $synthetic -or
      [IO.Path]::GetFileName($path) -notmatch '^td-pilot-(1|10|100)-MiB\.bin$'){
    throw 'Solo se permiten los archivos sintéticos del piloto'
   }
   $expectedSize=[long]$Matches[1]*1MB
  }
  $f=Get-RegularFile $path
  if($IsWindows -and $Action -eq 'Copy' -and $f.Length -ne $expectedSize){throw 'Tamaño sintético inesperado'}
  if($f.Length -le 0 -or $f.Length -gt 500MB -or $f.Name -match '\.td(part(\.json)?|enc)$'){throw 'Tamaño o formato'}
  $name=if($RemoteName){$RemoteName}else{$f.Name}
  $target=$dest+(Segment $name)
  $destination=Hash-Text ($Folder.Normalize().ToUpperInvariant()+'/'+$name.Normalize().ToUpperInvariant())
  $id=Hash-Text "$accountKey|$destination"
  $stage='Registro incompleto o en uso. No reintentar hasta revisar el historial'
  $state=Read-State
  $prior=$state.latest[$id]
  $stage='Pendiente sin reconciliar. Mantenga el original y revise la cuenta y el destino'
  foreach($entry in $state.latest.Values){
   if($entry.status -in 'UNCERTAIN','READING','MISMATCH' -and
      ($entry['v'] -ne 2 -or ($entry.destination -eq $destination -and $entry.id -ne $id))){
    throw 'Bloqueo de destino o asiento heredado'
   }
  }
  Assert-Space $f.Length
  $stream=[IO.File]::Open($f.FullName,'Open','Read','Read')
  try{
   $digest=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream))
   $stream.Position=0
   if($IsWindows -and $Action -eq 'Copy'){
    $proof=Get-RegularFile ($path+'.sha256')
    if([IO.File]::ReadAllText($proof.FullName).Trim() -cne $digest){throw 'Muestra alterada'}
   }
   if($prior -and $prior.digest -ne $digest){throw 'Origen distinto del registrado'}
   $event=[ordered]@{v=2;id=$id;account=$accountKey;destination=$destination;digest=$digest;
    bytes=$stream.Length;modified=$f.LastWriteTimeUtc.ToString('o');source=(Hash-Text $f.FullName)}
   $status=Probe $target
   if($status -eq 404 -and $Action -eq 'Copy'){
    if($prior){throw 'No repetir una publicación previa'}
    $stage='Presupuesto de ensayo o reserva de espacio insuficiente'
    if($state.up+$stream.Length -gt 5GB -or $state.down+$stream.Length -gt 5GB){throw 'Presupuesto'}
    Assert-Space $stream.Length
    $stage='Envío incierto. Revise Telegram y use Verify con el original antes de repetir'
    $event.status='UNCERTAIN';Save-Event $event
    $r=Request 'PUT' $target $stream
    try{if(!$r.IsSuccessStatusCode){throw 'PUT'}}finally{$r.Dispose()}
   }elseif($status -ne 207){$stage='Archivo ausente o inaccesible. No se reenvió';throw 'Destino'}
   $stage='No se pudo comparar el destino. Conserve el original y use Verify'
   if($state.down+$f.Length -gt 5GB){throw 'Presupuesto'}
   Assert-Space $f.Length
   $event.status='READING';Save-Event $event
   $r=Request 'GET' $target
   try{
    if([int]$r.StatusCode -ne 200){throw 'GET'}
    if($r.Content.Headers.ContentLength -ne $f.Length){
     $event.status='MISMATCH';Save-Event $event;throw 'Tamaño inesperado'
    }
    $data=$r.Content.ReadAsStream()
    $remote=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($data))
   }finally{$r.Dispose()}
   $event.recovered=$remote
   if($remote -ne $digest){
    $event.status='MISMATCH';Save-Event $event
    $stage='SHA-256 diferente. No se reemplazó el destino';throw 'Hash'
   }
   if((Get-FileHash -LiteralPath (Get-RegularFile $path).FullName).Hash -ne $digest){throw 'Cambio local'}
   $event.status='MATCHED';Save-Event $event
   Write-Host "SHA-256 coincide por WebDAV ($($f.Length) bytes). Falta recuperación independiente. Original conservado."
  }finally{$stream.Dispose()}
 }
} catch {throw "Proceso detenido. $stage. Ningún original eliminado por el piloto."}
finally{if($session){$session.lock.Dispose()};$client.Dispose()}
