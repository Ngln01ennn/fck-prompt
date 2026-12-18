# fck-prompt installer for Windows (PowerShell 5.1+ or 7+).
#   irm https://raw.githubusercontent.com/Ngln01ennn/fck-prompt/main/scripts/install.ps1 | iex
#   or, from a clone:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1 [-LocalWhisper] [-NoPlugin] [-Hook]
[CmdletBinding()]
param([switch]$LocalWhisper, [switch]$NoPlugin, [switch]$Hook)
$ErrorActionPreference = 'Stop'

function Say($m) { Write-Host "[fck-prompt] $m" }
function Die($m) { Write-Error "[fck-prompt] $m"; exit 1 }

$repo = if ($PSScriptRoot) { Split-Path -Parent $PSScriptRoot } else { '' }
if (-not $repo -or -not (Test-Path (Join-Path $repo 'package.json'))) {
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Die 'git is required' }
  $repo = if ($env:FCK_PROMPT_DIR) { $env:FCK_PROMPT_DIR } else { Join-Path $HOME '.fck-prompt\src' }
  if (Test-Path (Join-Path $repo '.git')) { git -C $repo pull --ff-only } else { git clone --depth 1 https://github.com/Ngln01ennn/fck-prompt.git $repo }
}
Say "repo: $repo"

if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Die 'Node.js 18+ is required (https://nodejs.org)' }
$nodeMajor = [int]((node -p 'process.versions.node').Split('.')[0])
if ($nodeMajor -lt 18) { Die "Node.js 18+ is required (found $nodeMajor)" }

$py = $null
foreach ($c in @('py -3', 'python', 'python3')) {
  $parts = $c.Split(' ')
  try {
    $ok = & $parts[0] @($parts[1..($parts.Length - 1)] | Where-Object { $_ }) -c 'import sys; print(sys.version_info >= (3, 10))' 2>$null
    if ($ok -eq 'True') { $py = $parts; break }
  } catch { }
}
if (-not $py) { Die 'Python 3.10+ is required (https://www.python.org/downloads/)' }
if (-not (Get-Command codex -ErrorAction SilentlyContinue)) { Say 'codex CLI not found: npm i -g @openai/codex; codex login' }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Say 'ffmpeg not found: voice capture will use sounddevice (installed below)' }

$venv = Join-Path $HOME '.fck-prompt\venv'
Say "python venv: $venv"
& $py[0] @($py[1..($py.Length - 1)] | Where-Object { $_ }) -m venv $venv
$vpy = Join-Path $venv 'Scripts\python.exe'
& $vpy -m pip install --quiet --upgrade pip
$extras = 'mic,hotkey'
if ($LocalWhisper) { $extras += ',local' }
& $vpy -m pip install --quiet -e "$(Join-Path $repo 'voice')[$extras]"

Say 'building the CLI'
Push-Location $repo
try { npm install --no-audit --no-fund --silent; npm run build --silent } finally { Pop-Location }
node (Join-Path $repo 'cli\dist\index.js') init --python $vpy

if (-not $NoPlugin -and (Get-Command codex -ErrorAction SilentlyContinue)) {
  Say 'adding the Codex plugin marketplace'
  codex plugin marketplace add $repo
}

if ($Hook) {
  # Native PowerShell variant of the UserPromptSubmit hook, for setups without a POSIX sh.
  $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
  $hooksFile = Join-Path $codexHome 'hooks.json'
  $script = (Join-Path $repo 'hooks\user-prompt-submit.ps1') -replace '\\', '/'
  if (Test-Path $hooksFile) {
    Say "$hooksFile exists; add this UserPromptSubmit command yourself: powershell -NoProfile -ExecutionPolicy Bypass -File `"$script`""
  } else {
    $json = @{ hooks = @{ UserPromptSubmit = @(@{ hooks = @(@{ type = 'command'; command = "powershell -NoProfile -ExecutionPolicy Bypass -File `"$script`""; timeout = 10 }) }) } } | ConvertTo-Json -Depth 8
    New-Item -ItemType Directory -Force -Path $codexHome | Out-Null
    [System.IO.File]::WriteAllText($hooksFile, $json, [System.Text.UTF8Encoding]::new($false))
    Say "wrote $hooksFile (review it in Codex with /hooks)"
  }
}

Say 'done. Try:'
Write-Host "  node $repo\cli\dist\index.js doctor"
Write-Host "  node $repo\cli\dist\index.js voice"
Write-Host '  codex  ->  $fix flaky login test'
