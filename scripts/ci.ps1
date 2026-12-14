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

# The tool surface (2.2): lint (names, titles, annotations, no orders in descriptions, <= 40 default tools, instructions <= 4,096)
# and tools.lock.json (a changed tool needs a CHANGELOG line, MCP03).
Invoke-Step 'tool lint' { & $py -m resolve_studio_mcp.toolcheck lint }
Invoke-Step 'tools.lock check' { & $py -m resolve_studio_mcp.toolcheck lock --check }
# The feature cards are the source (Phase 8): every card, the generated feature_routes.json and capabilities must agree.
Invoke-Step 'feature cards check' { & $py tools\catalog\cards.py --check }
Invoke-Step 'card report check' { & $py tools\catalog\card_report.py --check }
Invoke-Step 'card coverage check' { & $py tools\catalog\coverage.py --check }

# MCP Inspector (2.5): the real stdio server's tool list, strict (0 errors; 4 known warnings: call, fusion_call and set_keys take
# any JSON value by design). Needs Node.js (npx); skipped with a note when it is missing.
if (Get-Command npx -ErrorAction SilentlyContinue) {
    $env:RESOLVE_STUDIO_MCP_TOOLSETS = 'all'; $env:RESOLVE_STUDIO_MCP_PROJECTS = 'MCP_TEST'
    Invoke-Step 'inspector strict' { npx -y @modelcontextprotocol/inspector@2.18.0 --cli $py -m resolve_studio_mcp.server --method tools/list --strict --quiet | Out-Null }
    Remove-Item Env:RESOLVE_STUDIO_MCP_TOOLSETS, Env:RESOLVE_STUDIO_MCP_PROJECTS -ErrorAction SilentlyContinue
    Invoke-Step 'conformance' { & $py scripts\conformance.py }
} else { Write-Output 'CI inspector strict and conformance: skipped (no npx)' }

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
