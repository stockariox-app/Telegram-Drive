param([Parameter(Mandatory)][ValidateSet('sender','reader')][string]$Role)
$ErrorActionPreference='Stop'
$Role=$Role.ToLowerInvariant()
$python=(Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$codex=(Get-Command codex.cmd -CommandType Application | Select-Object -First 1).Source
$server=Join-Path $PSScriptRoot 'eva_storage.py'
function Assert-LocalEntry([string]$Path) {
    if($Path -notmatch '^C:\\' -or $Path.Contains('"') -or $Path -match '[%&|<>^!]'){throw 'Ruta no admitida'}
    $cursor='C:\'
    foreach($segment in $Path.Substring(3).Split('\')){
        $cursor=Join-Path $cursor $segment
        if([IO.File]::GetAttributes($cursor) -band 0x441400){throw 'Ruta redirigida'}
    }
}
foreach($path in @($python,$codex,$server,(Join-Path $PSScriptRoot 'videos_stdio.py'),
    (Join-Path $PSScriptRoot 'VIDEOS-01.schema.json'),(Join-Path $PSScriptRoot 'eva_storage_test.py'))){
    Assert-LocalEntry $path
}
$homeDir=if($env:CODEX_HOME){$env:CODEX_HOME}else{Join-Path $HOME '.codex'}
Assert-LocalEntry $homeDir
$config=Join-Path $homeDir 'config.toml'
Assert-LocalEntry $config
$name='td-eva-storage'
function Get-StorageRegistration {
    $raw=& $codex mcp get $name --json 2>$null
    if($LASTEXITCODE -eq 0){return ($raw | ConvertFrom-Json)}
}
function Test-StorageRegistration($value){
    return ($value.enabled -and $value.transport.type -eq 'stdio' -and
        $value.transport.command -eq $python -and $value.transport.args.Count -eq 4 -and
        ($value.transport.args -join '|') -ceq "-I|-B|$server|$Role")
}
$previous=Get-StorageRegistration
if($previous -and !(Test-StorageRegistration $previous)){throw 'Existe un registro diferente'}
& $python -I -B (Join-Path $PSScriptRoot 'eva_storage_test.py')
if($LASTEXITCODE){throw 'Falló stdio'}
if(!$previous){
    if(Select-String -LiteralPath $config -SimpleMatch $name -Quiet){throw 'Revisar registro existente'}
    & $codex mcp add $name -- $python -I -B $server $Role
    if($LASTEXITCODE){throw 'Falló registro'}
}
if(!(Test-StorageRegistration (Get-StorageRegistration))){throw 'Revisar configuración'}
"OK $name $Role stdio"
