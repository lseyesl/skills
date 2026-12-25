# Sets the toolkit up on Windows.
#   powershell -ExecutionPolicy Bypass -File setup.ps1 [-Blender "path\to\blender.exe"] [-UseBpy]
# Nothing is installed into your system: packages go to $env:DOLLKIT_HOME (default: .cache\dollkit in your user folder).
param([string]$Blender = $env:DOLLKIT_BLENDER, [switch]$UseBpy)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
[Console]::OutputEncoding = [Text.Encoding]::UTF8; $env:PYTHONUTF8 = '1'
if ($Blender -and (Test-Path -LiteralPath $Blender -PathType Container)) { $Blender = Join-Path $Blender 'blender.exe' }
if (-not $Blender -and -not $UseBpy) {
  $c = Get-Command blender -ErrorAction SilentlyContinue
  if ($c) { $Blender = $c.Source }
  else {
    $places = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) | Where-Object { $_ }
    $all = foreach ($p in $places) { Get-ChildItem -Path (Join-Path $p 'Blender Foundation\Blender*\blender.exe'), (Join-Path $p 'Steam\steamapps\common\Blender\blender.exe') -ErrorAction SilentlyContinue }
    $best = $all | Sort-Object { $_.VersionInfo.FileVersionRaw } -Descending | Select-Object -First 1
    if ($best) { $Blender = $best.FullName }
  }
}
# any Python will do to start with; Blender brings one along
$py = $null
if ($Blender -and -not $UseBpy) {
  if (-not (Test-Path -LiteralPath $Blender)) { Write-Host "no such file: $Blender"; exit 1 }
  $f = Get-ChildItem -Path (Join-Path (Split-Path -Parent $Blender) '*\python\bin\python.exe') -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($f) { $py = $f.FullName }
}
if (-not $py) {
  foreach ($n in @($env:DOLLKIT_PYTHON, 'python', 'py') | Where-Object { $_ }) {
    try { & $n -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>$null; if ($LASTEXITCODE -eq 0) { $py = $n; break } } catch { }
  }
}
if (-not $py) { Write-Host 'Neither Blender nor Python 3.10+ was found. Install Blender from https://www.blender.org/download/ or pass -Blender "path\to\blender.exe"'; exit 1 }
$more = @(); if ($UseBpy) { $more += '--use-bpy' } elseif ($Blender) { $more += @('--blender', $Blender) }
& $py (Join-Path $here 'bootstrap.py') @more
exit $LASTEXITCODE
