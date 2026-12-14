# Run in the reviewed checkout. Add a separate, read-only profile entry only.
param([Parameter(Mandatory)][ValidateSet('sender','reader')][string]$Role)
$ErrorActionPreference='Stop'
if($HOME -notmatch '^C:\\' -or ($env:CODEX_HOME -and $env:CODEX_HOME -notmatch '^C:\\')){
    throw 'Fixed system profile required'
}
$role=$Role.ToLowerInvariant()
$rev='6caea421a8a8290e2638eec462a265a592be8e1f'
$name='td-drive-live'
$python=(Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$codex=(Get-Command codex.cmd -CommandType Application | Select-Object -First 1).Source
$homeDir=if($env:CODEX_HOME){$env:CODEX_HOME}else{Join-Path $HOME '.codex'}
$config=Join-Path $homeDir 'config.toml'
function Assert-DriveLivePath([string]$Path) {
    if($Path -notmatch '^C:\\[^:*?"<>|%&!^/]+$' -or $Path -match '(^|\\)\.{1,2}(\\|$)'){throw 'Unsupported local path'}
    $cursor='C:\'
    foreach($segment in $Path.Substring(3).Split('\')){
        $cursor=Join-Path $cursor $segment
        if([IO.File]::GetAttributes($cursor) -band 0x5c1400){throw 'Unsupported redirection'}
    }
}
foreach($path in @($PSScriptRoot,$python,$codex,$config)){Assert-DriveLivePath $path}
$dest=Join-Path $HOME 'td-drive-live-6caea42'
Assert-DriveLivePath $HOME
if(![IO.Directory]::Exists($dest)){[void][IO.Directory]::CreateDirectory($dest)}
Assert-DriveLivePath $dest
$files=@('drive_live.py','drive_live_e2e.py','live_catalog.py','native_link.py','videos_stdio.py',
         'video_batch.py','v01_preflight.py','VIDEOS-01.schema.json','folders.txt')
foreach($item in (Get-ChildItem -LiteralPath $dest -Force)){
    if($item.Name -ceq 'reviewed-image.sha256'){
        Assert-DriveLivePath $item.FullName
        if($item.PSIsContainer -or $item.Length -notin 64,65,66 -or
           [IO.File]::ReadAllText($item.FullName).Trim() -cnotmatch '^[a-f0-9]{64}$'){
            throw 'Invalid release pin'
        }
        continue
    }
    if($item.Name -cnotin $files){throw 'Unexpected file in release directory'}
}
foreach($file in $files){
    $src=Join-Path $PSScriptRoot $file
    $dst=Join-Path $dest $file
    Assert-DriveLivePath $src
    $expected=git -C $PSScriptRoot rev-parse --verify ($rev+':tools/drive-local/'+$file)
    if($LASTEXITCODE -or $expected -notmatch '^[a-f0-9]{40}$'){throw 'Missing reviewed tree'}
    $actual=git -C $PSScriptRoot hash-object --path=$file $src
    if($LASTEXITCODE -or $actual -cne $expected){throw 'Unreviewed source'}
    if(![IO.File]::Exists($dst)){[IO.File]::Copy($src,$dst,$false)}
    Assert-DriveLivePath $dst
    if((Get-FileHash -LiteralPath $src).Hash -cne (Get-FileHash -LiteralPath $dst).Hash){throw 'Local version conflict'}
}
$server=Join-Path $dest 'drive_live.py'
$argvList=@('-I','-B','-S',$server,$role)
function Get-DriveLiveRecord {
    $data=& $codex mcp get $name --json 2>$null
    if(!$LASTEXITCODE){return ($data|ConvertFrom-Json)}
}
function Confirm-DriveLiveRecord($record){
    return ($record.enabled -and $record.transport.type -ceq 'stdio' -and
            $record.transport.command -eq $python -and
            ($record.transport.args -join '|') -ceq ($argvList -join '|'))
}
$previous=Get-DriveLiveRecord
if($previous -and !(Confirm-DriveLiveRecord $previous)){throw 'Registration conflict'}
if(!$previous){
    if(Select-String -LiteralPath $config -SimpleMatch $name -Quiet){throw 'Existing entry'}
    & $python -I -B -S (Join-Path $dest 'drive_live_e2e.py')
    if($LASTEXITCODE){throw 'Stdio failed'}
    & $codex mcp add $name -- $python @argvList
    if($LASTEXITCODE){throw 'Registration failed'}
}
if(!(Confirm-DriveLiveRecord (Get-DriveLiveRecord))){throw 'Registration not confirmed'}
"OK $name $role stdio"
