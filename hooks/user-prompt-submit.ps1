# Codex UserPromptSubmit hook for native Windows PowerShell (5.1+ / 7+).
# Same behaviour as user-prompt-submit.sh: short prompts and $skill calls get repo context and
# verification rules on stdout (added by Codex as developer context); longer prompts pass through.
$ErrorActionPreference = 'SilentlyContinue'
$raw = [Console]::In.ReadToEnd()
try { $prompt = ($raw | ConvertFrom-Json).prompt } catch { exit 0 }
if ([string]::IsNullOrWhiteSpace($prompt)) { exit 0 }

$words = @($prompt.Trim() -split '\s+').Count
$skillCall = $prompt -match '^\$(ship|fix|ui|review|voice|autoprompt)\b'
if (-not $skillCall -and $words -gt 8) { exit 0 }

$root = (git rev-parse --show-toplevel 2>$null)
if (-not $root) { $root = (Get-Location).Path }
$branch = (git -C $root rev-parse --abbrev-ref HEAD 2>$null)
if (-not $branch) { $branch = 'no git' }
$dirty = @(git -C $root status --porcelain 2>$null).Count
$top = (Get-ChildItem -Force -Name $root | Where-Object { $_ -notin '.git', 'node_modules', '.venv', 'dist', 'build' } | Select-Object -First 25) -join ' '

$testCmd = ''
if ((Test-Path "$root/package.json") -and (Select-String -Quiet -Path "$root/package.json" -Pattern '"test"')) { $testCmd = 'npm test' }
elseif ((Test-Path "$root/pyproject.toml") -or (Test-Path "$root/pytest.ini")) { $testCmd = 'pytest -q' }
elseif (Test-Path "$root/Cargo.toml") { $testCmd = 'cargo test' }
elseif (Test-Path "$root/go.mod") { $testCmd = 'go test ./...' }
if (-not $testCmd) { $testCmd = "the project's tests or a direct check" }

$agents = if (Test-Path "$root/AGENTS.md") { 'AGENTS.md present: follow it' } else { 'no AGENTS.md (consider $autoprompt to create one)' }

@"
[fck-prompt] The user sent a short prompt ($words words). Treat it as a complete instruction; do not ask for a longer prompt.
Repo: $root | branch: $branch | uncommitted files: $dirty
Top level: $top
Conventions: $agents
Verify before you finish:
- Inspect the relevant files before editing; keep the diff minimal and on-task.
- Run $testCmd and report the result.
- End with the changed files and one line on how you verified them.
"@
exit 0
