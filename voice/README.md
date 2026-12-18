# fck-prompt-voice

The Python half of `fck-prompt`: microphone capture, push-to-talk, transcription and the speech-to-spec cleaner.
It prints one JSON object per utterance on stdout; the TypeScript CLI (`fck-prompt voice`) reads it and pipes the spec into `codex exec`.

```bash
pip install -e "voice[mic,hotkey]"          # capture + push-to-talk
pip install -e "voice[local]"               # optional: local faster-whisper
python -m fck_prompt_voice --once           # record until Enter, transcribe, print the spec
python -m fck_prompt_voice --key f9         # hold F9 to talk, release to send
python -m fck_prompt_voice --text "um so fix the login bug in auth.ts"   # no mic: clean text only
```

Transcription backends, in `--stt auto` order:

| Backend | When it is used | Setup |
| --- | --- | --- |
| `faster-whisper` | the package is importable | `pip install -e "voice[local]"` |
| `whisper.cpp` | `whisper-cli` (or `main`) is on PATH and `FCK_PROMPT_WHISPER_MODEL` points at a ggml model | build whisper.cpp |
| `openai` | `OPENAI_API_KEY` is set | your own API key |

Capture uses `sounddevice` when installed and falls back to `ffmpeg` (`dshow` on Windows, `avfoundation` on macOS, `pulse`/`alsa` on Linux).
