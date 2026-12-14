. "$PSScriptRoot/LocalPaths.ps1"
function Get-PilotDav {
$paths=Get-PilotProfile
$shortcut=Get-RegularFile "$($paths.Roaming)\Microsoft\Windows\Network Shortcuts\jumaDrive\target.lnk"
$settings=Get-RegularFile "$($paths.Roaming)\com.cameronamer.telegramdrive\webdav_settings.json"
$binary=Get-RegularFile "$($paths.Local)\Telegram Drive\app.exe"
$ln=(New-Object -ComObject WScript.Shell).CreateShortcut($shortcut.FullName).TargetPath
if($ln -cnotmatch '^\\\\127\.0\.0\.1@8551\\DavWWWRoot\\dav\\([a-f0-9]{64})\\?$'){throw 'Formato'}
$key=$Matches[1]
$url="http://127.0.0.1:8551/dav/$key/"

$cfg=Get-Content -LiteralPath $settings.FullName -Raw | ConvertFrom-Json
$listeners=@(Get-NetTCPConnection -State Listen -LocalPort 8551)
if($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1'){throw 'Puerto no exclusivo'}
$proc=Get-Process -Id $listeners[0].OwningProcess
if(!$cfg.enabled -or $cfg.expose_unlocked_encrypted -or $cfg.port -ne 8551){throw 'Configuración inesperada'}
if($proc.Path -ne $binary.FullName -or $cfg.token_hash -ne [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::ASCII.GetBytes($key)))){throw 'Servicio o enlace distinto'}
if((Get-FileHash -LiteralPath (Get-RegularFile $proc.Path).FullName).Hash -ne 'B662447F3AF233867AEF0C91476F3CC05899210BB031A1A9337E80E431ED8111'){throw 'Revalidar distribución'}
return @{link=$ln;url=$url}
}
