<p align="center"><img src="assets/banner.png" alt="fck-prompt: stop typing prompts for GPT-6.3 Astra" width="100%"></p>

<p align="center">
  <a href="https://github.com/Ngln01ennn/fck-prompt/actions/workflows/ci.yml"><img src="https://github.com/Ngln01ennn/fck-prompt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111216" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Codex-plugin-4F46E5" alt="Codex plugin">
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-supported-111216" alt="Windows, macOS, Linux">
</p>

# fck-prompt

Stop typing prompts for GPT-6.3 Astra. Type one word, or hold a key and say one rough sentence.

`fck-prompt` is two small things built only on official Codex interfaces:

1. **A Codex plugin** with six one-word skills (`$ship`, `$fix`, `$ui`, `$review`, `$voice`, `$autoprompt`) and a `UserPromptSubmit` hook. The hook gives very short prompts repo context and verification rules.
2. **A push-to-talk CLI** for Windows, macOS and Linux. Hold F9, speak, release. Your sentence is transcribed locally with Whisper, or through the OpenAI Audio API with your own key. Filler is stripped, and the result becomes a `$skill` spec piped into `codex exec -m gpt-6.3-astra` over stdin.

## Install

**Codex plugin** (the skills and the hook):

```bash
codex plugin marketplace add Ngln01ennn/fck-prompt
```

**CLI and voice** (one of):

```bash
npx --yes github:Ngln01ennn/fck-prompt init                                   # config only; uses your Python for voice
bash scripts/install.sh [--local-whisper]             # macOS / Linux: venv, voice deps, CLI, plugin
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 [-LocalWhisper] [-Hook]   # Windows
```

Then run `npx --yes github:Ngln01ennn/fck-prompt doctor`. It checks `codex`, Python 3.10+, the audio backend, speech-to-text and the plugin.

## How it flows

```mermaid
flowchart LR
  A["hold F9 · speak"] --> B["capture.py<br/>16 kHz WAV"]
  B --> C["transcribe.py<br/>faster-whisper · whisper.cpp · OpenAI Audio"]
  T["fck-prompt run &quot;rough thought&quot;"] --> D
  C --> D["intent.py<br/>strip fillers · detect skill · files · constraints"]
  D --> E["$fix / $ship / $ui ... spec"]
  E -->|stdin| F["codex exec -m gpt-6.3-astra<br/>--sandbox workspace-write -"]
  W["type $ship in Codex"] --> H["UserPromptSubmit hook<br/>repo context + verify rules"] --> F2["Codex + skill"]
```

What a spoken sentence becomes:

```text
you said:  "um so like fix the login bug in src slash auth dot ts but don't touch the session cookie"

$fix
Goal: Fix the login bug in src/auth.ts.
Files: src/auth.ts
Constraints:
- Don't touch the session cookie.
Done when: a regression test fails before the patch and passes after it, and the full suite is green.

→ codex exec -m gpt-6.3-astra --sandbox workspace-write -c 'model_reasoning_effort="medium"' -
```

## Skills

| Skill | Use it for | What it does |
| --- | --- | --- |
| `$ship` | a feature in one line | inspects the repo, makes a five-line plan, writes code and tests, verifies the diff |
| `$fix` | something broken | reproduces, names the root cause `file:line`, writes a failing regression test, minimal patch, green suite |
| `$ui` | a screen or component | uses your design tokens, bans generic AI styling, checks 375 px and 1280 px |
| `$review` | the current diff | severity-ranked bugs, security issues and edge cases, each with a concrete patch |
| `$voice` | a pasted transcript | recovers goal, files and constraints from messy speech, resolves "auth dot ts" to a real path |
| `$autoprompt` | a vague five-word idea | writes a short execution spec, runs it, records durable rules in `AGENTS.md` |

Start a lean, cache-friendly `AGENTS.md` with `npx --yes github:Ngln01ennn/fck-prompt init --agents` (template in `templates/AGENTS.md`, under 1 KB).

## CLI

```bash
npx --yes github:Ngln01ennn/fck-prompt run "uh add csv export to the invoices page"   # clean, confirm, run
npx --yes github:Ngln01ennn/fck-prompt run "review the payment module" --effort high --sandbox read-only
npx --yes github:Ngln01ennn/fck-prompt voice                  # hold F9, speak, release
npx --yes github:Ngln01ennn/fck-prompt voice --once --seconds 8
npx --yes github:Ngln01ennn/fck-prompt run "fix flaky api test" --dry-run   # print the spec and the codex command only
npx --yes github:Ngln01ennn/fck-prompt skills | doctor | validate
```

`npx --yes github:Ngln01ennn/fck-prompt` runs the CLI straight from this repository (npm builds it on first run), so nothing has to be published to npm. The install scripts do not put `fck-prompt` on PATH; from a clone, the same commands work as `node cli/dist/index.js <command>`.

Config lives in `~/.fck-prompt/config.json`: `model`, `effort` (`minimal`…`xhigh`), `sandbox`, `python`, `stt`, `hotkey`, `confirm`.

Voice backends, chosen automatically in this order:

| Backend | Runs | Setup |
| --- | --- | --- |
| `faster-whisper` | locally, offline | `pip install -e "voice[local]"` or `--local-whisper` |
| `whisper.cpp` | locally, offline | `whisper-cli` on PATH + `FCK_PROMPT_WHISPER_MODEL=/path/ggml-base.en.bin` |
| `openai` | OpenAI Audio API | `OPENAI_API_KEY` (your key, your account) |

Microphone capture uses `sounddevice` when installed and otherwise falls back to `ffmpeg`: `dshow` on Windows (set `FCK_PROMPT_MIC` to choose a device), `avfoundation` on macOS, and `pulse` or `alsa` on Linux. On Wayland, global hotkeys may be blocked; use `voice --once`.

## Repository layout

```text
.codex-plugin/plugin.json      Codex plugin manifest
.agents/plugins/marketplace.json   marketplace entry for `codex plugin marketplace add`
skills/<name>/SKILL.md         the six skills
hooks/                         UserPromptSubmit hook (hooks.json, .sh, .ps1)
cli/                           TypeScript CLI: index, codex bridge, doctor, config (Vitest)
voice/                         Python: capture, transcribe, intent, hotkey (pytest)
scripts/                       install.sh, install.ps1
templates/AGENTS.md            lean starter
```

## FAQ

**Is this legal and within the terms of service?**
Yes. It only uses official, documented interfaces:
- the Codex plugin format and `codex plugin marketplace add`;
- `codex exec` with the prompt on stdin;
- the `UserPromptSubmit` hook.

Speech is transcribed on your machine, or with your own OpenAI API key. Nothing scrapes the ChatGPT UI, shares accounts or bypasses limits.

**Does it send my audio anywhere?**
Only if you choose the `openai` backend. The local backends never leave your machine, and recordings are written to a temp file that is deleted afterwards.

**Why Python and TypeScript?**
Audio capture and Whisper are at home in Python. The CLI and the Codex bridge are at home in Node, next to `@openai/codex`. Each half has its own tests.

**The hook did not run.**
Codex skips plugin hooks until you trust them. Open `/hooks` in Codex and approve the fck-prompt hook. On Windows without a POSIX `sh`, run `scripts\install.ps1 -Hook` to register the PowerShell version.

## Development

```bash
npm ci && npm run build && npm test && npm run validate
python -m pip install -e "voice[dev]" && python -m pytest voice/tests -q
python assets/banner-src/render.py     # re-render assets/banner.png
```

MIT © Ngln01ennn
