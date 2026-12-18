#!/bin/sh
# Codex UserPromptSubmit hook (POSIX sh; macOS, Linux, Git Bash/WSL on Windows).
# Reads the hook JSON on stdin. For ultra-short prompts (<= 8 words) or $skill calls it prints
# repo context and verification rules; Codex adds plain stdout to the turn as developer context.
# Longer prompts pass through untouched (no output, exit 0).
set -u
input=$(cat)

prompt=""
if command -v python3 >/dev/null 2>&1; then
  prompt=$(printf '%s' "$input" | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("prompt",""))
except Exception: pass' 2>/dev/null)
fi
if [ -z "$prompt" ]; then
  # fallback without python: first "prompt":"..." value, escapes left as-is
  prompt=$(printf '%s' "$input" | sed -n 's/.*"prompt"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)
fi
[ -n "$prompt" ] || exit 0

words=$(printf '%s' "$prompt" | wc -w | tr -d ' ')
# shellcheck disable=SC2016  # the $skill names are literal patterns
case "$prompt" in
  '$ship'*|'$fix'*|'$ui'*|'$review'*|'$voice'*|'$autoprompt'*) skill_call=1 ;;
  *) skill_call=0 ;;
esac
[ "$skill_call" -eq 1 ] || [ "$words" -le 8 ] || exit 0

root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
branch=$(git -C "$root" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "no git")
dirty=$(git -C "$root" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
# shellcheck disable=SC2010  # directory listing is only shown as context
top=$(ls -1A "$root" 2>/dev/null | grep -v -E '^(\.git|node_modules|\.venv|dist|build)$' | head -n 25 | tr '\n' ' ')

test_cmd=""
[ -f "$root/package.json" ] && grep -q '"test"' "$root/package.json" && test_cmd="npm test"
[ -z "$test_cmd" ] && { [ -f "$root/pyproject.toml" ] || [ -f "$root/pytest.ini" ]; } && test_cmd="pytest -q"
[ -z "$test_cmd" ] && [ -f "$root/Cargo.toml" ] && test_cmd="cargo test"
[ -z "$test_cmd" ] && [ -f "$root/go.mod" ] && test_cmd="go test ./..."

agents="no AGENTS.md (consider \$autoprompt to create one)"
[ -f "$root/AGENTS.md" ] && agents="AGENTS.md present: follow it"

cat <<CTX
[fck-prompt] The user sent a short prompt ($words words). Treat it as a complete instruction; do not ask for a longer prompt.
Repo: $root | branch: $branch | uncommitted files: $dirty
Top level: $top
Conventions: $agents
Verify before you finish:
- Inspect the relevant files before editing; keep the diff minimal and on-task.
- Run ${test_cmd:-the project tests or a direct check} and report the result.
- End with the changed files and one line on how you verified them.
CTX
exit 0
