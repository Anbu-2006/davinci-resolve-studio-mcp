# Local CI for resolve-studio-mcp: the checks that must be green before every commit.
# Run from anywhere:  powershell -NoProfile -File scripts\ci.ps1        (-Fast: only the repo's own Python)
# Exit code 0 = green. Nothing here needs Resolve: tests/fake_resolve.py stands in for it.
param([switch]$Fast, [string[]]$Pythons = @())

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$py = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Output "CI: no .venv in $repo (python -m venv .venv; .venv\Scripts\pip install -e .[dev])"; exit 2 }

$results = [ordered]@{}
function Invoke-Step([string]$name, [scriptblock]$run) {
    $t = Get-Date
    & $run
    $ok = ($LASTEXITCODE -eq 0)
    $results[$name] = @{ ok = $ok; seconds = [math]::Round(((Get-Date) - $t).TotalSeconds, 1) }
    Write-Output ("CI {0}: {1} ({2} s)" -f $name, ($(if ($ok) { 'green' } else { 'RED' })), $results[$name].seconds)
}

Invoke-Step 'ruff check' { & $py -m ruff check . }
Invoke-Step 'ruff format' { & $py -m ruff format --check . }
Invoke-Step 'pytest' { & $py -m pytest -q -x --no-header }

# Checks that later phases of the v0.5.0 build add. Each runs as soon as its script exists; until then CI says so plainly.
$later = [ordered]@{
    'tool lint'        = 'scripts\tool_lint.py'      # titles, annotations, descriptions, result sizes (R24)
    'tools.lock check' = 'scripts\tools_lock.py'     # the public tool list and schemas did not change by accident
}
foreach ($name in $later.Keys) {
    $script = Join-Path $repo $later[$name]
    if (Test-Path $script) { Invoke-Step $name { & $py $script --check } }
    else { Write-Output "CI ${name}: not built yet ($($later[$name]) is missing)" }
}

# Other Pythons (3.10 and 3.13 by default when -Pythons is not given and -Fast is off), through uv.
if (-not $Fast) {
    $extra = if ($Pythons.Count) { $Pythons } else { @('3.10', '3.13') }
    foreach ($v in $extra) {
        Invoke-Step "pytest $v" { uv run --quiet --isolated --no-project --python $v --with-editable '.[dev,ui]' pytest -q -x --no-header }
    }
}

$red = @($results.Keys | Where-Object { -not $results[$_].ok })
if ($red.Count) { Write-Output ("CI RED: " + ($red -join ', ')); exit 1 }
Write-Output 'CI GREEN'
exit 0
