#requires -Version 7.2
# Local only. No network, no overwrite, no automatic cleanup.
[CmdletBinding()]
param([ValidateSet(1,10,100)][int]$SizeMiB=1)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
. "$PSScriptRoot/LocalPaths.ps1"
if($IsWindows -and [IO.DriveInfo]::new('C:\').AvailableFreeSpace -lt (10GB+2*$SizeMiB*1MB)){
 throw 'No queda margen suficiente para la prueba.'
}
$root=Get-DriveRoot
$dir=Assert-LocalPath ([IO.Path]::Combine($root,'Synthetic')) -Directory -MayCreate
[void][IO.Directory]::CreateDirectory($dir)
$name="td-pilot-$SizeMiB-MiB.bin"
$target=Get-StatePath $dir $name
$block=[byte[]]::new(1MB)
$out=[IO.File]::Open($target,'CreateNew','Write','None')
try{
 for($i=0;$i -lt $SizeMiB;$i++){
  [Security.Cryptography.RandomNumberGenerator]::Fill($block)
  $out.Write($block,0,$block.Length)
 }
 $out.Flush($true)
}finally{$out.Dispose()}
$receipt=Get-StatePath $dir ($name+'.sha256')
$proof=[IO.File]::Open($receipt,'CreateNew','Write','None')
try{$proof.Write([Text.Encoding]::ASCII.GetBytes((Get-FileHash -LiteralPath $target).Hash))}finally{$proof.Dispose()}
[pscustomobject]@{File=$name;Bytes=$SizeMiB*1MB;SHA256=(Get-FileHash -LiteralPath $target).Hash}
