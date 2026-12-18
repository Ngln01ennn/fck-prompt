"""Pluggable speech-to-text.

Backends:
  * ``faster-whisper``  local, in-process (``pip install "fck-prompt-voice[local]"``)
  * ``whisper.cpp``     local, via the ``whisper-cli`` binary and a ggml model file
  * ``openai``          the OpenAI Audio API with your own ``OPENAI_API_KEY`` (stdlib HTTP, no SDK)

``pick_backend("auto")`` prefers local backends, then the API.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Protocol

OPENAI_URL = "https://api.openai.com/v1/audio/transcriptions"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini-transcribe"
DEFAULT_LOCAL_MODEL = "base.en"
WHISPER_CPP_BINARIES = ("whisper-cli", "whisper-cpp", "main")


class TranscriptionError(RuntimeError):
    pass


class Transcriber(Protocol):
    name: str

    def transcribe(self, wav_path: str | os.PathLike[str], language: str | None = None) -> str: ...


# ---------------------------------------------------------------- faster-whisper
class FasterWhisperBackend:
    name = "faster-whisper"

    def __init__(self, model: str = DEFAULT_LOCAL_MODEL, device: str = "auto", compute_type: str = "int8") -> None:
        self.model_name, self.device, self.compute_type = model, device, compute_type
        self._model = None

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    def transcribe(self, wav_path, language=None) -> str:
        if self._model is None:
            from faster_whisper import WhisperModel  # imported lazily: optional dependency

            self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type)
        segments, _info = self._model.transcribe(str(wav_path), language=language, vad_filter=True, beam_size=1)
        return " ".join(s.text.strip() for s in segments).strip()


# ---------------------------------------------------------------- whisper.cpp
def find_whisper_cpp() -> str | None:
    override = os.environ.get("FCK_PROMPT_WHISPER_BIN")
    if override and Path(override).exists():
        return override
    for name in WHISPER_CPP_BINARIES:
        found = shutil.which(name)
        # `main` is a generic name; only accept it when a model is configured too
        if found and (name != "main" or os.environ.get("FCK_PROMPT_WHISPER_MODEL")):
            return found
    return None


def parse_whisper_cpp_output(text: str) -> str:
    """whisper.cpp prints lines like '[00:00:00.000 --> 00:00:02.000]  fix the bug'; keep the words only."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("[") and "]" in line:
            line = line.split("]", 1)[1].strip()
        if line.startswith(("whisper_", "main:", "system_info", "output_")):
            continue
        out.append(line)
    return " ".join(out).strip()


class WhisperCppBackend:
    name = "whisper.cpp"

    def __init__(self, binary: str | None = None, model_path: str | None = None, threads: int = 4) -> None:
        self.binary = binary or find_whisper_cpp()
        self.model_path = model_path or os.environ.get("FCK_PROMPT_WHISPER_MODEL")
        self.threads = threads

    @staticmethod
    def available() -> bool:
        return find_whisper_cpp() is not None and bool(os.environ.get("FCK_PROMPT_WHISPER_MODEL"))

    def command(self, wav_path, language=None) -> list[str]:
        if not self.binary or not self.model_path:
            raise TranscriptionError("whisper.cpp needs a binary on PATH and FCK_PROMPT_WHISPER_MODEL set to a ggml model")
        return [self.binary, "-m", self.model_path, "-f", str(wav_path), "-l", language or "auto", "-t", str(self.threads), "-nt"]

    def transcribe(self, wav_path, language=None) -> str:
        proc = subprocess.run(self.command(wav_path, language), capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise TranscriptionError(f"whisper.cpp exited {proc.returncode}: {proc.stderr.strip()[-400:]}")
        return parse_whisper_cpp_output(proc.stdout)


# ---------------------------------------------------------------- OpenAI Audio API
def build_multipart(fields: dict[str, str], file_field: str, filename: str, data: bytes,
                    content_type: str = "audio/wav", boundary: str | None = None) -> tuple[bytes, str]:
    boundary = boundary or uuid.uuid4().hex
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode()
    )
    parts.append(data)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class OpenAIBackend:
    name = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None, url: str = OPENAI_URL, timeout: float = 60) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.model = model or os.environ.get("FCK_PROMPT_OPENAI_STT_MODEL", DEFAULT_OPENAI_MODEL)
        self.url, self.timeout = url, timeout

    @staticmethod
    def available() -> bool:
        return bool(os.environ.get("OPENAI_API_KEY"))

    def request(self, wav_path, language=None) -> urllib.request.Request:
        if not self.api_key:
            raise TranscriptionError("OPENAI_API_KEY is not set")
        fields = {"model": self.model, "response_format": "json"}
        if language:
            fields["language"] = language
        body, ctype = build_multipart(fields, "file", Path(wav_path).name, Path(wav_path).read_bytes())
        return urllib.request.Request(self.url, data=body, method="POST",
                                      headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": ctype})

    def transcribe(self, wav_path, language=None) -> str:
        req = self.request(wav_path, language)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            raise TranscriptionError(f"OpenAI Audio API returned {e.code}: {detail}") from e
        except urllib.error.URLError as e:
            raise TranscriptionError(f"OpenAI Audio API unreachable: {e.reason}") from e
        text = payload.get("text")
        if not isinstance(text, str):
            raise TranscriptionError(f"unexpected response: {str(payload)[:200]}")
        return text.strip()


# ---------------------------------------------------------------- selection
BACKENDS = {"faster-whisper": FasterWhisperBackend, "whisper.cpp": WhisperCppBackend, "openai": OpenAIBackend}
AUTO_ORDER = ("faster-whisper", "whisper.cpp", "openai")


def available_backends() -> list[str]:
    return [n for n in AUTO_ORDER if BACKENDS[n].available()]


def pick_backend(preference: str = "auto", **kwargs) -> Transcriber:
    if preference != "auto":
        if preference not in BACKENDS:
            raise TranscriptionError(f"unknown STT backend '{preference}' (choose {', '.join(BACKENDS)} or auto)")
        return BACKENDS[preference](**kwargs)
    for name in AUTO_ORDER:
        if BACKENDS[name].available():
            return BACKENDS[name](**kwargs) if kwargs else BACKENDS[name]()
    raise TranscriptionError(
        "no transcription backend found: pip install 'fck-prompt-voice[local]' for faster-whisper, "
        "put whisper-cli on PATH with FCK_PROMPT_WHISPER_MODEL set, or export OPENAI_API_KEY"
    )


def transcribe_bytes(wav: bytes, backend: Transcriber, language: str | None = None) -> str:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "utterance.wav"
        p.write_bytes(wav)
        return backend.transcribe(p, language)
