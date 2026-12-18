"""Cross-platform microphone capture to 16 kHz mono WAV.

Order of preference:
  1. ``sounddevice`` (PortAudio) when installed: ``pip install "fck-prompt-voice[mic]"``
  2. ``ffmpeg``: ``dshow`` on Windows, ``avfoundation`` on macOS, ``pulse`` then ``alsa`` on Linux

Recording runs until ``stop`` (a ``threading.Event``) is set or ``max_seconds`` passes.
"""

from __future__ import annotations

import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

SAMPLE_RATE = 16_000
MIN_SECONDS = 0.35


class MicError(RuntimeError):
    pass


def pcm16_to_wav(pcm: bytes, rate: int = SAMPLE_RATE, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_duration(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav), "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


# ---------------------------------------------------------------- sounddevice
def sounddevice_available() -> bool:
    return importlib.util.find_spec("sounddevice") is not None and importlib.util.find_spec("numpy") is not None


def record_sounddevice(stop: threading.Event, max_seconds: float = 60, device: str | int | None = None) -> bytes:
    import sounddevice as sd  # optional dependency

    chunks: list[bytes] = []

    def on_audio(indata, _frames, _time, status):  # noqa: ANN001 - PortAudio callback signature
        if status:
            print(f"[mic] {status}", file=sys.stderr)
        chunks.append(bytes(indata))

    try:
        with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", device=device, callback=on_audio):
            start = time.monotonic()
            while not stop.is_set() and time.monotonic() - start < max_seconds:
                time.sleep(0.02)
    except Exception as e:  # PortAudioError has no stable import path across versions
        raise MicError(f"could not open the microphone with sounddevice: {e}") from e
    return pcm16_to_wav(b"".join(chunks))


# ---------------------------------------------------------------- ffmpeg fallback
def parse_dshow_devices(stderr: str) -> list[str]:
    """Audio device names from `ffmpeg -list_devices true -f dshow -i dummy`."""
    names: list[str] = []
    in_audio = False
    for line in stderr.splitlines():
        if "DirectShow audio devices" in line:
            in_audio = True
            continue
        if "DirectShow video devices" in line:
            in_audio = False
            continue
        m = re.search(r'"([^"]+)"\s*\(audio\)', line)
        if m:
            names.append(m.group(1))
        elif in_audio and "Alternative name" not in line:
            m = re.search(r'\]\s+"([^"]+)"', line)
            if m:
                names.append(m.group(1))
    return list(dict.fromkeys(names))


def list_dshow_devices(ffmpeg: str = "ffmpeg") -> list[str]:
    proc = subprocess.run([ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    return parse_dshow_devices(proc.stderr)


def ffmpeg_input_args(platform: str, device: str | None = None) -> list[str]:
    if platform.startswith("win"):
        if not device:
            raise MicError("no Windows microphone name: set FCK_PROMPT_MIC or run `fck-prompt doctor` to list devices")
        return ["-f", "dshow", "-i", f"audio={device}"]
    if platform == "darwin":
        return ["-f", "avfoundation", "-i", f":{device or '0'}"]
    return ["-f", "pulse", "-i", device or "default"]


def record_ffmpeg(stop: threading.Event, max_seconds: float = 60, device: str | None = None) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MicError("no audio backend: install ffmpeg, or `pip install \"fck-prompt-voice[mic]\"` for sounddevice")
    platform = sys.platform
    device = device or os.environ.get("FCK_PROMPT_MIC")
    if platform.startswith("win") and not device:
        found = list_dshow_devices(ffmpeg)
        if not found:
            raise MicError("ffmpeg found no DirectShow microphone; check Windows privacy settings for microphone access")
        device = found[0]
    attempts = [ffmpeg_input_args(platform, device)]
    if platform.startswith("linux"):
        attempts.append(["-f", "alsa", "-i", device or "default"])
    last_err = ""
    for args in attempts:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "mic.wav"
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args, "-ac", "1", "-ar", str(SAMPLE_RATE),
                   "-t", str(max_seconds), str(out)]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            while proc.poll() is None and not stop.is_set():
                time.sleep(0.03)
            if proc.poll() is None:
                try:
                    proc.communicate(b"q", timeout=5)  # ffmpeg stops cleanly on 'q'
                except subprocess.TimeoutExpired:
                    proc.kill()
            err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
            if out.exists() and out.stat().st_size > 44:
                return out.read_bytes()
            last_err = err.strip()[-300:]
    raise MicError(f"ffmpeg could not record from the microphone: {last_err or 'no audio captured'}")


# ---------------------------------------------------------------- public API
def record(stop: threading.Event | None = None, max_seconds: float = 60, device: str | None = None,
           backend: str = "auto") -> bytes:
    """Record until ``stop`` is set (or ``max_seconds``) and return WAV bytes."""
    stop = stop or threading.Event()
    if backend == "sounddevice" or (backend == "auto" and sounddevice_available()):
        wav = record_sounddevice(stop, max_seconds, device)
    else:
        wav = record_ffmpeg(stop, max_seconds, device)
    if wav_duration(wav) < MIN_SECONDS:
        raise MicError("recording too short: hold the key while you speak")
    return wav


def record_for(seconds: float, **kwargs) -> bytes:
    stop = threading.Event()
    timer = threading.Timer(seconds, stop.set)
    timer.start()
    try:
        return record(stop, max_seconds=seconds + 1, **kwargs)
    finally:
        timer.cancel()


def device_report() -> dict:
    """What `fck-prompt doctor` shows about audio input."""
    report: dict = {"sounddevice": sounddevice_available(), "ffmpeg": shutil.which("ffmpeg"), "platform": sys.platform, "devices": []}
    if report["sounddevice"]:
        try:
            import sounddevice as sd

            report["devices"] = [d["name"] for d in sd.query_devices() if d.get("max_input_channels", 0) > 0]
        except Exception as e:  # pragma: no cover - depends on host audio stack
            report["error"] = str(e)
    elif report["ffmpeg"] and sys.platform.startswith("win"):
        report["devices"] = list_dshow_devices(report["ffmpeg"])
    return report
