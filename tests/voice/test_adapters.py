"""The faster-whisper and Piper adapters against stand-in packages, and `load_models`."""

import io
import json
import sys
import types
import wave
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest

from core.config import Config, SttConfig
from core.models import ModelUnavailable
from core.voice import load_models
from core.voice.kokoro import MODEL, VOICES, Kokoro
from core.voice.stt import FILES, FasterWhisper, folder
from core.voice.synth import DEFAULT_VOICE, Piper
from tests.fakes.app import settings_for

SILENCE = np.zeros(16_000, dtype=np.float32)


class Whisper:
    made: ClassVar[list[tuple[str, dict[str, Any]]]] = []
    asked: ClassVar[list[dict[str, Any]]] = []
    max_length = 448
    hf_tokenizer = types.SimpleNamespace(  # one token a word
        encode=lambda text, add_special_tokens: types.SimpleNamespace(ids=text.split())
    )

    def __init__(self, path: str, **kwargs: Any) -> None:
        self.made.append((path, kwargs))

    def transcribe(self, audio: Any, **kwargs: Any) -> tuple[list[Any], None]:
        self.asked.append(kwargs)
        return [types.SimpleNamespace(text=" Jarvis,"), types.SimpleNamespace(text=" hello. ")], None


@pytest.fixture
def whisper(monkeypatch: pytest.MonkeyPatch) -> type[Whisper]:
    Whisper.made.clear()
    Whisper.asked.clear()
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Whisper))
    return Whisper


def files(models: Path) -> None:
    folder(models, "base").mkdir(parents=True)
    for name in FILES:
        (folder(models, "base") / name).write_bytes(b"x")


def test_speech_to_text_is_loaded_and_asked_as_configured(tmp_path: Path, whisper: type[Whisper]) -> None:
    files(tmp_path)
    stt = FasterWhisper(tmp_path, SttConfig())
    assert stt.transcribe(SILENCE, ["Jarvis", "Yuki"]) == "Jarvis, hello."
    assert stt.transcribe(SILENCE, []) == "Jarvis, hello."
    assert whisper.made == [
        (
            str(tmp_path / "faster-whisper-base"),
            {"device": "cpu", "compute_type": "int8", "cpu_threads": 4, "local_files_only": True},
        )
    ]
    first, second = whisper.asked
    assert first["beam_size"] == 1 and first["language"] == "en" and first["hotwords"] == "Jarvis and Yuki are names."
    assert first["vad_filter"] is True
    assert second["hotwords"] is None


def test_speech_to_text_without_its_files_or_package_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ModelUnavailable, match=r"model\.bin"):
        FasterWhisper(tmp_path, SttConfig()).load()
    files(tmp_path)
    monkeypatch.setitem(sys.modules, "faster_whisper", None)  # makes the import fail
    with pytest.raises(ModelUnavailable, match="not installed"):
        FasterWhisper(tmp_path, SttConfig()).transcribe(SILENCE, [])


class Voice:
    loads: ClassVar[list[tuple[str, int]]] = []  # the model file and the number of threads
    scales: ClassVar[list[float | None]] = []
    config = types.SimpleNamespace(sample_rate=22_050, length_scale=1.0)

    def __init__(self, session: tuple[str, int], config: Any) -> None:
        assert config == {"made": "from the voice's file"}
        self.loads.append(session)

    def synthesize(self, text: str, syn_config: Any = None) -> list[Any]:
        self.scales.append(syn_config and syn_config.length_scale)
        return [types.SimpleNamespace(audio_int16_bytes=b"\x01\x00" * 100) for _ in range(2)]


@pytest.fixture
def piper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Piper:
    Voice.loads.clear()
    Voice.scales.clear()
    package = types.SimpleNamespace(
        PiperVoice=Voice,
        PiperConfig=types.SimpleNamespace(from_dict=dict),
        SynthesisConfig=types.SimpleNamespace,
    )
    monkeypatch.setitem(sys.modules, "piper_tts", package)
    onnxruntime = types.SimpleNamespace(
        SessionOptions=types.SimpleNamespace,
        InferenceSession=lambda path, sess_options, providers: (path, sess_options.intra_op_num_threads),
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", onnxruntime)
    (tmp_path / f"{DEFAULT_VOICE}.onnx").write_bytes(b"x")
    (tmp_path / f"{DEFAULT_VOICE}.onnx.json").write_text(json.dumps({"made": "from the voice's file"}), "utf-8")
    return Piper(tmp_path)


@pytest.mark.parametrize(("pitch", "rate", "scale"), [(1.0, 22_050, None), (1.2, 26_460, 1.2)])
def test_piper_gives_a_wav_and_shifts_pitch(piper: Piper, pitch: float, rate: int, scale: float | None) -> None:
    for _ in range(2):
        data = piper.synthesize("Hello.", DEFAULT_VOICE, pitch)
    with wave.open(io.BytesIO(data)) as heard:
        assert (heard.getframerate(), heard.getnchannels(), heard.getsampwidth(), heard.getnframes()) == (
            rate,
            1,
            2,
            200,
        )
    assert [threads for _, threads in Voice.loads] == [4] and Voice.scales == [scale, scale]


def test_an_unknown_voice_is_unavailable(piper: Piper) -> None:
    with pytest.raises(ModelUnavailable, match="nobody"):
        piper.synthesize("Hello.", "nobody", 1.0)


def test_loading_the_models_never_raises_for_what_is_missing(tmp_path: Path) -> None:
    settings = settings_for(tmp_path, config=Config(models_dir=str(tmp_path / "none")))
    stt, synth = load_models(settings)
    with pytest.raises(ModelUnavailable):
        stt.transcribe(SILENCE, [])
    with pytest.raises(ModelUnavailable):
        synth["piper"].synthesize("Hello.", DEFAULT_VOICE, 1.0)


def test_kokoro_without_files_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(ModelUnavailable):
        Kokoro(tmp_path).synthesize("Hello.", "af_heart", 1.05)


def test_kokoro_raises_the_pitch_and_runs_on_four_threads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (MODEL, VOICES):
        (tmp_path / name).write_bytes(b"x")
    asked: dict[str, Any] = {}

    class Engine:
        @classmethod
        def from_session(cls, session: Any, voices: str) -> "Engine":
            asked["threads"] = session.options.intra_op_num_threads
            return cls()

        def create(self, text: str, **kwargs: Any) -> tuple[Any, int]:
            asked.update(kwargs)
            return np.array([2.0, -2.0, 0.0], dtype=np.float32), 24_000

    runtime = types.SimpleNamespace(
        SessionOptions=types.SimpleNamespace,
        InferenceSession=lambda path, sess_options, providers: types.SimpleNamespace(options=sess_options),
    )
    monkeypatch.setitem(sys.modules, "kokoro_onnx", types.SimpleNamespace(Kokoro=Engine))
    monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
    with wave.open(io.BytesIO(Kokoro(tmp_path).synthesize("Hello.", "af_heart", 1.25))) as heard:
        assert (heard.getframerate(), heard.getnframes()) == (30_000, 3)
        assert np.frombuffer(heard.readframes(3), dtype="<i2").tolist() == [32767, -32767, 0]
    assert (asked["threads"], asked["speed"], asked["voice"]) == (4, 0.8, "af_heart")
