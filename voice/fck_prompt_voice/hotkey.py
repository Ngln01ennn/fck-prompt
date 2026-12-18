"""Push-to-talk runner (Windows / macOS / Linux) and single-shot CLI.

stdout carries only results (a prompt, or one JSON object per utterance with --json);
everything human-facing goes to stderr so the TypeScript CLI can pipe stdout safely.

  python -m fck_prompt_voice                 hold F9, speak, release; repeat (Ctrl+C to quit)
  python -m fck_prompt_voice --count 1       one push-to-talk utterance, then exit
  python -m fck_prompt_voice --once          press Enter to start... speak... Enter to stop
  python -m fck_prompt_voice --once --seconds 6
  python -m fck_prompt_voice --text "uh fix the flaky test in api/users.py"
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import threading
import time

from . import __version__
from .capture import MicError, device_report, record, record_for
from .intent import SKILLS, parse
from .transcribe import TranscriptionError, available_backends, pick_backend


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def emit(transcript: str, args: argparse.Namespace, backend: str, seconds: float | None) -> None:
    intent = parse(transcript, source="voice" if backend != "text" else "text", default_skill=args.default_skill)
    if args.json:
        data = intent.to_dict()
        data.update({"transcript": transcript, "backend": backend, "seconds": seconds})
        print(json.dumps(data, ensure_ascii=False), flush=True)
    else:
        print(intent.to_prompt(), flush=True)


def transcribe_wav(wav: bytes, args: argparse.Namespace) -> tuple[str, str]:
    from .transcribe import transcribe_bytes

    backend = pick_backend(args.stt)
    log(f"[fck-prompt] transcribing with {backend.name} ...")
    text = transcribe_bytes(wav, backend, args.language)
    if not text:
        raise TranscriptionError("heard nothing: speak closer to the microphone or check the input device")
    return text, backend.name


def run_once(args: argparse.Namespace) -> int:
    if args.seconds:
        log(f"[fck-prompt] recording for {args.seconds:g}s ... speak now")
        wav = record_for(args.seconds, device=args.device, backend=args.capture)
    else:
        input_ = sys.stdin if sys.stdin.isatty() else open("CON" if sys.platform.startswith("win") else "/dev/tty")
        log("[fck-prompt] press Enter to start recording")
        input_.readline()
        stop = threading.Event()
        holder: dict = {}

        def worker() -> None:
            try:
                holder["wav"] = record(stop, max_seconds=args.max_seconds, device=args.device, backend=args.capture)
            except Exception as e:  # surfaced below
                holder["err"] = e

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        log("[fck-prompt] recording ... press Enter to stop")
        input_.readline()
        stop.set()
        t.join()
        if "err" in holder:
            raise holder["err"]
        wav = holder["wav"]
    text, name = transcribe_wav(wav, args)
    emit(text, args, name, None)
    return 0


def parse_key(name: str):
    from pynput import keyboard

    n = name.strip().lower()
    if hasattr(keyboard.Key, n):
        return getattr(keyboard.Key, n)
    if len(n) == 1:
        return keyboard.KeyCode.from_char(n)
    raise SystemExit(f"unknown key '{name}': use f1-f12, ctrl_r, alt_r, caps_lock, or a single character")


def run_push_to_talk(args: argparse.Namespace) -> int:
    if importlib.util.find_spec("pynput") is None:
        log("[fck-prompt] push-to-talk needs pynput: pip install \"fck-prompt-voice[hotkey]\" (or use --once)")
        return 2
    from pynput import keyboard

    key = parse_key(args.key)
    state = {"stop": None, "thread": None, "wav": None, "err": None, "t0": 0.0}
    done = threading.Event()
    count = {"n": 0}
    lock = threading.Lock()

    def start_recording() -> None:
        stop = threading.Event()
        state.update(stop=stop, wav=None, err=None, t0=time.monotonic())

        def worker() -> None:
            try:
                state["wav"] = record(stop, max_seconds=args.max_seconds, device=args.device, backend=args.capture)
            except Exception as e:
                state["err"] = e

        state["thread"] = threading.Thread(target=worker, daemon=True)
        state["thread"].start()
        log(f"[fck-prompt] recording ... release {args.key} to send")

    def finish_recording() -> None:
        state["stop"].set()
        state["thread"].join()
        seconds = round(time.monotonic() - state["t0"], 2)
        state["stop"] = None
        if state["err"]:
            log(f"[fck-prompt] {state['err']}")
            return
        try:
            text, name = transcribe_wav(state["wav"], args)
            emit(text, args, name, seconds)
            count["n"] += 1
        except TranscriptionError as e:
            log(f"[fck-prompt] {e}")
            return
        if args.count and count["n"] >= args.count:
            done.set()

    def on_press(k) -> None:
        if k == key and state["stop"] is None:
            with lock:
                start_recording()

    def on_release(k):
        if k == key and state["stop"] is not None:
            with lock:
                finish_recording()
            if done.is_set():
                return False
        return None

    log(f"[fck-prompt] hold {args.key} to talk (Ctrl+C to quit)")
    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        try:
            listener.join()
        except KeyboardInterrupt:
            log("[fck-prompt] bye")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="fck-prompt-voice", description="Push-to-talk voice → clean Codex task spec.")
    ap.add_argument("--version", action="version", version=f"fck-prompt-voice {__version__}")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="single shot: Enter to start/stop, or --seconds N")
    mode.add_argument("--text", help="skip the microphone and clean this text")
    mode.add_argument("--device-report", action="store_true", help="print audio/STT diagnostics as JSON")
    ap.add_argument("--seconds", type=float, help="with --once: record a fixed number of seconds")
    ap.add_argument("--key", default="f9", help="push-to-talk key (default: f9)")
    ap.add_argument("--count", type=int, default=0, help="exit after N utterances (0 = keep listening)")
    ap.add_argument("--stt", default="auto", choices=("auto", "faster-whisper", "whisper.cpp", "openai"))
    ap.add_argument("--capture", default="auto", choices=("auto", "sounddevice", "ffmpeg"))
    ap.add_argument("--device", help="input device (name or index); FCK_PROMPT_MIC also works")
    ap.add_argument("--language", help="spoken language code, e.g. en (default: auto-detect)")
    ap.add_argument("--max-seconds", type=float, default=90)
    ap.add_argument("--default-skill", choices=SKILLS, default="voice")
    ap.add_argument("--json", action="store_true", help="print one JSON object per utterance")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.device_report:
            report = device_report()
            report["stt"] = available_backends()
            print(json.dumps(report))
            return 0
        if args.text is not None:
            emit(args.text, args, "text", None)
            return 0
        if args.once:
            return run_once(args)
        return run_push_to_talk(args)
    except (MicError, TranscriptionError) as e:
        log(f"[fck-prompt] {e}")
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
