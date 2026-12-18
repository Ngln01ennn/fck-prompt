import io
import json
import urllib.error

import pytest

from fck_prompt_voice import capture, transcribe
from fck_prompt_voice.transcribe import (
    OpenAIBackend,
    TranscriptionError,
    WhisperCppBackend,
    build_multipart,
    parse_whisper_cpp_output,
    pick_backend,
)


@pytest.fixture()
def wav_file(tmp_path):
    p = tmp_path / "a.wav"
    p.write_bytes(capture.pcm16_to_wav(b"\x00\x00" * 16000))  # 1 s of silence
    return p


def test_pcm16_to_wav_roundtrip():
    wav = capture.pcm16_to_wav(b"\x01\x00" * 8000)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    assert capture.wav_duration(wav) == pytest.approx(0.5)


def test_build_multipart_layout():
    body, ctype = build_multipart({"model": "m1"}, "file", "a.wav", b"DATA", boundary="XYZ")
    assert ctype == "multipart/form-data; boundary=XYZ"
    text = body.decode()
    assert 'name="model"\r\n\r\nm1\r\n' in text
    assert 'name="file"; filename="a.wav"' in text
    assert "Content-Type: audio/wav\r\n\r\nDATA\r\n--XYZ--\r\n" in text


def test_parse_whisper_cpp_output_strips_timestamps_and_logs():
    out = "whisper_init: loading model\n[00:00:00.000 --> 00:00:02.000]  fix the\n[00:00:02.000 --> 00:00:03.500]  login bug\n"
    assert parse_whisper_cpp_output(out) == "fix the login bug"


def test_whisper_cpp_command(wav_file):
    b = WhisperCppBackend(binary="/bin/whisper-cli", model_path="/m/ggml-base.en.bin", threads=2)
    assert b.command(wav_file, "en") == ["/bin/whisper-cli", "-m", "/m/ggml-base.en.bin", "-f", str(wav_file), "-l", "en", "-t", "2", "-nt"]


def test_whisper_cpp_requires_model(wav_file, monkeypatch):
    monkeypatch.delenv("FCK_PROMPT_WHISPER_MODEL", raising=False)
    with pytest.raises(TranscriptionError):
        WhisperCppBackend(binary="/bin/whisper-cli").command(wav_file)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_openai_backend_sends_multipart_and_reads_text(wav_file, monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["auth"], seen["ctype"], seen["body"] = req.full_url, req.get_header("Authorization"), req.get_header("Content-type"), req.data
        return FakeResponse(json.dumps({"text": " fix the login bug "}).encode())

    monkeypatch.setattr(transcribe.urllib.request, "urlopen", fake_urlopen)
    text = OpenAIBackend(api_key="sk-test", model="gpt-4o-mini-transcribe").transcribe(wav_file, language="en")
    assert text == "fix the login bug"
    assert seen["url"] == transcribe.OPENAI_URL
    assert seen["auth"] == "Bearer sk-test"
    assert seen["ctype"].startswith("multipart/form-data; boundary=")
    assert b'name="model"\r\n\r\ngpt-4o-mini-transcribe' in seen["body"]
    assert b'name="language"\r\n\r\nen' in seen["body"]


def test_openai_backend_http_error_is_readable(wav_file, monkeypatch):
    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad key"}'))

    monkeypatch.setattr(transcribe.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(TranscriptionError, match="401"):
        OpenAIBackend(api_key="sk-bad").transcribe(wav_file)


def test_openai_backend_needs_key(wav_file, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(TranscriptionError, match="OPENAI_API_KEY"):
        OpenAIBackend().request(wav_file)


def test_pick_backend_auto_order(monkeypatch):
    monkeypatch.setattr(transcribe.FasterWhisperBackend, "available", staticmethod(lambda: False))
    monkeypatch.setattr(transcribe.WhisperCppBackend, "available", staticmethod(lambda: False))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    assert pick_backend("auto").name == "openai"
    monkeypatch.setattr(transcribe.FasterWhisperBackend, "available", staticmethod(lambda: True))
    assert pick_backend("auto").name == "faster-whisper"


def test_pick_backend_nothing_available(monkeypatch):
    for cls in (transcribe.FasterWhisperBackend, transcribe.WhisperCppBackend, transcribe.OpenAIBackend):
        monkeypatch.setattr(cls, "available", staticmethod(lambda: False))
    with pytest.raises(TranscriptionError, match="no transcription backend"):
        pick_backend("auto")
    with pytest.raises(TranscriptionError, match="unknown STT backend"):
        pick_backend("siri")


def test_dshow_device_parsing():
    stderr = (
        '[dshow @ 000] "Integrated Webcam" (video)\n'
        '[dshow @ 000] "Microphone Array (Realtek Audio)" (audio)\n'
        '[dshow @ 000]   Alternative name "@device_cm_{33D9A762}"\n'
    )
    assert capture.parse_dshow_devices(stderr) == ["Microphone Array (Realtek Audio)"]
    assert capture.ffmpeg_input_args("win32", "Mic") == ["-f", "dshow", "-i", "audio=Mic"]
    assert capture.ffmpeg_input_args("darwin") == ["-f", "avfoundation", "-i", ":0"]
    assert capture.ffmpeg_input_args("linux") == ["-f", "pulse", "-i", "default"]
    with pytest.raises(capture.MicError):
        capture.ffmpeg_input_args("win32")


def test_text_mode_end_to_end(capsys):
    from fck_prompt_voice.hotkey import main

    assert main(["--text", "um so review the billing module", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["skill"] == "review" and data["backend"] == "text"
    assert data["prompt"].startswith("$review\nGoal: Review the billing module.")
