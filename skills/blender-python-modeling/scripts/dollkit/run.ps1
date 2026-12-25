# .\run.ps1 script.py arguments...   (see run.py)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$dk = if ($env:DOLLKIT_HOME) { $env:DOLLKIT_HOME } else { Join-Path $HOME '.cache\dollkit' }
$f = Join-Path $dk 'python.txt'
if (-not (Test-Path -LiteralPath $f)) { Write-Host "dollkit is not set up yet: run $here\setup.ps1 first"; exit 1 }
[Console]::OutputEncoding = [Text.Encoding]::UTF8; $env:PYTHONUTF8 = '1'
$list = @(foreach ($a in $args) { if ($a -is [array]) { $a -join ',' } else { "$a" } })     # PowerShell turns  a,b  into a list; the scripts want one word
& ([IO.File]::ReadAllText($f).Trim()) (Join-Path $here 'run.py') @list
exit $LASTEXITCODE
