#requires -Version 7.2
[CmdletBinding()]
param([ValidateRange(1024,65535)][int]$DavPort=8551)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if(!$IsWindows){throw 'Diagnóstico exclusivo de Windows. No se realizó ninguna prueba del equipo.'}
. "$PSScriptRoot/LocalPaths.ps1"
try{
 $disk=[IO.DriveInfo]::new('C:\')
 if($disk.DriveType -ne 'Fixed'){throw 'Volumen'}
 $os=Get-CimInstance Win32_OperatingSystem -Property FreePhysicalMemory
 $service=Get-Service -Name WebClient -ErrorAction SilentlyContinue
 $webState=if($service){$service.Status.ToString()}else{'unavailable'}
 $listeners=@(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $DavPort)
 $localOnly=($listeners.Count -eq 1 -and $listeners[0].LocalAddress -eq '127.0.0.1')
 $result=[ordered]@{
  windows=$true;powerShell=$PSVersionTable.PSVersion.ToString()
  freeRamMiB=[math]::Floor($os.FreePhysicalMemory/1024)
  freeCGiB=[math]::Round($disk.AvailableFreeSpace/1GB,2)
  tOccupied=([Environment]::GetLogicalDrives() -contains 'T:\' -or $null -ne (Get-PSDrive T -ErrorAction SilentlyContinue))
  webClient=$webState;webDavLoopbackOnly=$localOnly
  winFspService=($null -ne (Get-Service WinFsp.Launcher -ErrorAction SilentlyContinue))
  appVersion=$null;signature=$null;binarySha256=$null
  independentRecovery='pending';quotaGiB='unconfirmed'
 }
 if($localOnly){
  $owner=Get-Process -Id $listeners[0].OwningProcess
  $binary=Get-RegularFile $owner.Path
  $info=$binary.VersionInfo
  if($info.ProductName -eq 'Telegram Drive'){
   $result.appVersion=$info.ProductVersion
   $result.signature=(Get-AuthenticodeSignature -LiteralPath $binary.FullName).Status.ToString()
   $result.binarySha256=(Get-FileHash -LiteralPath $binary.FullName -Algorithm SHA256).Hash
  }
 }
 $usage=Get-Content -Raw -LiteralPath (Get-RegularFile "$env:APPDATA\com.cameronamer.telegramdrive\bandwidth.json").FullName | ConvertFrom-Json
 if($usage.period -eq 'weekly'){
  $result.quotaGiB=$usage.limit_bytes/1GB
  $result.upBytes=$usage.up_bytes
  $result.downBytes=$usage.down_bytes
 }
 $src="$env:LOCALAPPDATA\DriveLocal\Synthetic\td-pilot-1-MiB.bin"
 $dst="$env:USERPROFILE\Downloads\td-pilot-1-MiB.bin"
 try{
  $original=Get-RegularFile $src
  $restored=Get-RegularFile $dst
  $receipt=Get-RegularFile ($src+'.sha256')
  if($original.Length -eq 1MB -and $restored.Length -eq 1MB -and $receipt.Length -eq 64){
   $expected=[IO.File]::ReadAllText($receipt.FullName)
   if((Get-FileHash -LiteralPath $original.FullName).Hash -ceq $expected -and
      (Get-FileHash -LiteralPath $restored.FullName).Hash -ceq $expected){
    $result.independentRecovery='native-1MiB-local-match'
   }
  }
 }catch{$result.independentRecovery='unavailable'}
 $result | ConvertTo-Json
}catch{throw 'No se pudo confirmar el diagnóstico completo de Windows. Conserve el montaje existente.'}
