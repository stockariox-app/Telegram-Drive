# Pure path checks precede all probes. Only use within this user's private profile.
function Assert-LocalPath([string]$Path,[switch]$MayCreate,[switch]$Directory) {
 if([string]::IsNullOrWhiteSpace($Path) -or $Path -match '[\x00-\x1f]' -or
    $Path -match '(^|[\\/])\.{1,2}([\\/]|$)'){throw 'Ruta no admitida.'}
 if($IsWindows){
  if($Path -notmatch '^C:\\[^:/*?"<>|]+$' -or $Path -match '[. ](\\|$)|\\(CON|PRN|AUX|NUL|COM\d|LPT\d)(\.|\\|$)' -or
     [IO.DriveInfo]::new('C:\').DriveType -ne 'Fixed'){throw 'Se requiere una ruta local absoluta de C.'}
 }elseif($Path -notmatch '^/[^/]' -or $Path.Contains('\')){throw 'Ruta no admitida.'}
 $full=[IO.Path]::GetFullPath($Path)
 $current=[IO.Path]::GetPathRoot($full)
 $segments=$full.Substring($current.Length).Split([IO.Path]::DirectorySeparatorChar)
 foreach($segment in $segments){
  if(!$segment){throw 'Ruta ambigua.'}
  $current=[IO.Path]::Combine($current,$segment)
  try{$attrs=[int][IO.File]::GetAttributes($current)}
  catch [IO.FileNotFoundException],[IO.DirectoryNotFoundException] {
   if($MayCreate -and $current -eq $full){return $full}
   throw 'Ruta ausente o no disponible.'
  }
  # ReparsePoint, Offline, RecallOnOpen, RecallOnDataAccess.
  if(($attrs -band 0x441400) -or
     ([bool]($attrs -band 16) -ne ($current -ne $full -or $Directory.IsPresent))){
   throw 'Ruta redirigida, no local o de tipo incorrecto.'
  }
 }
 return $full
}
function Get-DriveRoot {
 $local=[Environment]::GetFolderPath('LocalApplicationData','DoNotVerify')
 if($IsWindows -and ($local -ine $env:LOCALAPPDATA -or $local -ine "$env:USERPROFILE\AppData\Local")){
  throw 'Perfil redirigido. No se ha abierto el diario.'
 }
 $base=Assert-LocalPath $local -Directory
 $rootPath=Assert-LocalPath ([IO.Path]::Combine($base,'DriveLocal')) -Directory -MayCreate
 if(![IO.Directory]::Exists($rootPath)){
  [void][IO.Directory]::CreateDirectory($rootPath)
  if(!$IsWindows){[IO.File]::SetUnixFileMode($rootPath,[IO.UnixFileMode]448)}
 }
 return Assert-LocalPath $rootPath -Directory
}
function Get-RegularFile([string]$Path){
 $localPath=Assert-LocalPath $Path
 $item=Get-Item -LiteralPath $localPath -Force
 if($item -isnot [IO.FileInfo] -or $item.LinkType){throw 'Archivo enlazado o no disponible.'}
 return $item
}
function Get-StatePath([string]$Root,[string]$Name){
 $p=Assert-LocalPath ([IO.Path]::Combine($Root,$Name)) -MayCreate
 if([IO.File]::Exists($p)){[void](Get-RegularFile $p)}
 return $p
}

function Get-PilotKnownFolder([string]$Name){
 return [Environment]::GetFolderPath([Environment+SpecialFolder]$Name,'DoNotVerify')
}
function Get-PilotProfile {
 # Check every supplied string before touching any of the configured paths.
 $profilePath=$env:USERPROFILE
 $localPath=$env:LOCALAPPDATA
 $roamingPath=$env:APPDATA
 if(!$IsWindows -or $profilePath -notmatch '^C:\\[^:/*?"<>|\x00-\x1f]+$' -or
    $profilePath -match '[. ](\\|$)|\\$' -or
    $localPath -ine "$profilePath\AppData\Local" -or
    $roamingPath -ine "$profilePath\AppData\Roaming" -or
    $profilePath -ine (Get-PilotKnownFolder UserProfile) -or
    $localPath -ine (Get-PilotKnownFolder LocalApplicationData) -or
    $roamingPath -ine (Get-PilotKnownFolder ApplicationData)){
  throw 'Perfil no local o redirigido.'
 }
 return @{
  Local=(Assert-LocalPath $localPath -Directory)
  Roaming=(Assert-LocalPath $roamingPath -Directory)
 }
}
