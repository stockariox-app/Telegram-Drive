#requires -Version 7.2
$ErrorActionPreference='Stop'
. "$PSScriptRoot/LocalPaths.ps1"
$paths=Get-PilotProfile
$base=Assert-LocalPath "$($paths.Local)\DriveLocal" -Directory
$usageFile=Get-RegularFile "$($paths.Roaming)\com.cameronamer.telegramdrive\bandwidth.json"
$inventoryFile=Get-RegularFile "$base\inventory.json"
[void](Get-RegularFile "$base\events.jsonl")
$outputFile=Get-StatePath $base 'Panel.html'
$usage=Get-Content -LiteralPath $usageFile.FullName -Raw | ConvertFrom-Json
$inv=Get-Content -LiteralPath $inventoryFile.FullName -Raw | ConvertFrom-Json
$stats=node "$PSScriptRoot\summary.mjs" --summary | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or !$stats){throw 'Registro de respaldo no disponible'}
$free=[math]::Round([IO.DriveInfo]::new('C').AvailableFreeSpace/1GB,2)
$volume=if([IO.Directory]::Exists('T:\')){'Accesible'}else{'Sin acceso'}
$used=[math]::Round(($usage.up_bytes+$usage.down_bytes)/1GB,3)
$quota=[math]::Round($usage.limit_bytes/1GB,1)
$rows=foreach($letter in 'C','G','H'){
 $items=$inv.categories.psobject.Properties | Where-Object Name -like "$letter*"
 $total=($items.Value | Measure-Object logical -Sum).Sum
 $files=($items.Value | Measure-Object files -Sum).Sum
 $video=($items | Where-Object Name -eq "$($letter)_video").Value.logical
 "<tr><th>$letter</th><td>$files</td><td>$([math]::Round($total/1GB,2))</td><td>$([math]::Round($video/1GB,2))</td></tr>"
}
$html=@"
<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>StockarioX · Respaldo personal</title>
<style>
body{background:#f4f7f9;color:#122e40;font:16px/1.55 system-ui;margin:auto;padding:5vw;max-width:920px}
h1{font-size:clamp(30px,5vw,50px);line-height:1.05;margin:.4em 0}small{color:#34616a}
section{display:flex;gap:14px;flex-wrap:wrap;margin:28px 0}article{background:white;border-radius:14px;flex:1;padding:22px;min-width:150px}
b{display:block;font-size:26px;color:#006757}table{width:100%;text-align:right;border-collapse:collapse}
td,th{padding:10px;border-bottom:1px solid #cddce0}th:first-child{text-align:left}aside{border-left:4px solid #db932f;padding-left:15px}
</style>
<small>STOCKARIOX / ALMACENAMIENTO PERSONAL</small><h1>Estado de los respaldos</h1>
Instantánea del $(Get-Date -Format 'dd/MM/yyyy HH:mm:ss') · Para actualizar, ejecuta Panel.ps1
<section><article>Unidad T:<b>$volume</b></article><article>Libre en C:<b>$free GiB</b></article><article>Uso semanal en GiB<b>$used / $quota</b></article></section>
<h2>Verificación SHA-256</h2>
<p>$([int]$stats.legacyMatches+[int]$stats.webdavMatched) coincidencias históricas · $([int]$stats.uncertain) sin confirmar · $([int]$stats.mismatch) diferencias</p>
<p>Recuperaciones independientes sin recibo vinculado · $([int]$stats.legacyMatches+[int]$stats.webdavMatched)</p>
<aside>Conserva los originales. El historial incluye pruebas sintéticas. Una coincidencia no autoriza eliminar el archivo.</aside>
<h2>Inventario parcial</h2><table><tr><th>Unidad</th><th>Archivos</th><th>GiB lógicos</th><th>GiB de video</th></tr>$rows</table>
<p>$([int]$inv.candidates) candidatos · $([int]$inv.possibleFiles) con tamaño y extensión repetidos. La cuota contratada de Google no se deduce de las unidades virtuales.</p>
<small>MCP local de consulta · Sin acceso remoto de EVA a los archivos · Sin limpieza automática</small></html>
"@
[void](Get-StatePath $base 'Panel.html')
Set-Content -LiteralPath $outputFile -Value $html -Encoding utf8
