# Reproduce one round like R0/scripts/run.sh (full 134, gpt-5.4, right.codes).
# Prerequisites:
#   $env:API_KEY = '<right.codes codex key>'
# Optional:
#   $env:APPLESEED_SOPBENCH_PATH = '<path to SOPBench repo>'   # required for real eval, not stub
#   $env:FALLBACK_API_BASE / $env:FALLBACK_API_KEY         # same as production if you use fallback

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$OutDir = Join-Path $PSScriptRoot "repro-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

if (-not $env:API_KEY) {
    Write-Error "Set API_KEY to your https://www.right.codes/codex/v1 key."
}

$env:PYTHONPATH = $Root
$env:EXPERIMENT_MCP_SESSION = "manual"
$env:PYTHONUTF8 = "1"
Set-Location $Root

$args = @(
    "-m", "engine.autoresearch.run_autoresearch",
    "--project-dir", $OutDir,
    "--model", "gpt-5.4",
    "--api-base", "https://www.right.codes/codex/v1",
    "--api-key", $env:API_KEY,
    "--tasks-path", "data/bank_tasks.json",
    "--benchmark-name", "sopbench-bank-rightcodes-fallback-repro",
    "--max-steps", "18",
    "--max-rounds", "1",
    "--baseline", "0.91",
    "--threshold", "0.02",
    "--fresh"
)
if ($env:FALLBACK_API_BASE -and $env:FALLBACK_API_KEY) {
    $args += @("--fallback-api-base", $env:FALLBACK_API_BASE, "--fallback-api-key", $env:FALLBACK_API_KEY)
}

Write-Host "Output: $OutDir"
& python @args
