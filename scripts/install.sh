#!/usr/bin/env bash
# fck-prompt installer for macOS and Linux.
#   curl -fsSL https://raw.githubusercontent.com/Ngln01ennn/fck-prompt/main/scripts/install.sh | bash
#   or, from a clone:  bash scripts/install.sh [--local-whisper] [--no-plugin]
set -euo pipefail

LOCAL_WHISPER=0
PLUGIN=1
for arg in "$@"; do
  case "$arg" in
    --local-whisper) LOCAL_WHISPER=1 ;;
    --no-plugin) PLUGIN=0 ;;
    -h|--help) sed -n '2,5p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1m[fck-prompt]\033[0m %s\n' "$*"; }
die() { printf '[fck-prompt] error: %s\n' "$*" >&2; exit 1; }

REPO="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." 2>/dev/null && pwd || true)"
if [ ! -f "$REPO/package.json" ] || ! grep -q '"name": "fck-prompt"' "$REPO/package.json"; then
  command -v git >/dev/null || die "git is required"
  REPO="${FCK_PROMPT_DIR:-$HOME/.fck-prompt/src}"
  if [ -d "$REPO/.git" ]; then git -C "$REPO" pull --ff-only; else git clone --depth 1 https://github.com/Ngln01ennn/fck-prompt.git "$REPO"; fi
fi
say "repo: $REPO"

command -v node >/dev/null || die "Node.js 18+ is required (https://nodejs.org)"
node -e 'process.exit(+process.versions.node.split(".")[0] >= 18 ? 0 : 1)' || die "Node.js 18+ is required"
PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || die "Python 3.10+ is required"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || die "Python 3.10+ is required ($PY is older)"
command -v codex >/dev/null || say "codex CLI not found: npm i -g @openai/codex && codex login"
command -v ffmpeg >/dev/null || say "ffmpeg not found: voice capture will need sounddevice (installed below)"

VENV="$HOME/.fck-prompt/venv"
say "python venv: $VENV"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
EXTRAS="mic,hotkey"
[ "$LOCAL_WHISPER" -eq 1 ] && EXTRAS="$EXTRAS,local"
"$VENV/bin/python" -m pip install --quiet -e "$REPO/voice[$EXTRAS]"

say "building the CLI"
(cd "$REPO" && npm install --no-audit --no-fund --silent && npm run build --silent)
node "$REPO/cli/dist/index.js" init --python "$VENV/bin/python"

if [ "$PLUGIN" -eq 1 ] && command -v codex >/dev/null; then
  say "adding the Codex plugin marketplace"
  codex plugin marketplace add "$REPO" || say "could not add the marketplace; run: codex plugin marketplace add Ngln01ennn/fck-prompt"
fi

say "done. Try:"
echo "  node $REPO/cli/dist/index.js doctor"
echo "  node $REPO/cli/dist/index.js voice"
echo "  codex  →  \$fix flaky login test"
