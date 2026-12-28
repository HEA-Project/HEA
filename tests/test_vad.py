"""VAD adapter tests using synthetic PCM WAVs and a stub Silero module."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import wave

from hea.speech import (
    SpeechBackendUnavailable,
    SpeechConfigurationError,
    SpeechInputError,
    SpeechProcessError,
    SileroVADBackend,
    VADConfig,
    VADResult,
    SpeechInterval,
)


def write_wav(path: Path, *, rate: int = 16000, channels: int = 1, width: int = 2, frames: int = 16000) -> None:
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(width)
        output.setframerate(rate)
        output.writeframes(b"\x00" * frames * channels * width)


class FakeSamples(list):
    def astype(self, _dtype):
        return self

    def __imul__(self, factor):
        for index, value in enumerate(self):
            self[index] = value * factor
        return self


class VADBackendTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.audio = self.root / "sample.wav"
        write_wav(self.audio)

    def tearDown(self):
        self.temp.cleanup()

    def fake_silero(self, result=None):
        numpy = types.ModuleType("numpy")
        numpy.float32 = float
        numpy.frombuffer = lambda raw, dtype: FakeSamples([0.0] * (len(raw) // 2))
        torch = types.ModuleType("torch")
        torch.from_numpy = lambda array: array
        silero = types.ModuleType("silero_vad")
        silero.load_silero_vad = lambda **kwargs: object()
        silero.get_speech_timestamps = lambda audio, model, **kwargs: (
            [{"start": 1000, "end": 5000}] if result is None else result
        )
        return {"numpy": numpy, "torch": torch, "silero_vad": silero}

    async def test_detect_returns_sample_based_intervals_and_metadata(self):
        backend = SileroVADBackend()
        with patch.dict(sys.modules, self.fake_silero()):
            result = await backend.detect(self.audio)
        self.assertIsInstance(result, VADResult)
        self.assertEqual(result.sample_rate, 16000)
        self.assertEqual(result.audio_duration_seconds, 1.0)
        self.assertEqual(len(result.intervals), 1)
        self.assertEqual(result.intervals[0].start_seconds, 1000 / 16000)
        self.assertEqual(result.intervals[0].duration_seconds, 4000 / 16000)
        self.assertEqual(result.model, "silero-vad")

    async def test_empty_speech_list_is_valid(self):
        backend = SileroVADBackend()
        with patch.dict(sys.modules, self.fake_silero(result=[])):
            result = await backend.detect(self.audio)
        self.assertEqual(result.intervals, ())

    async def test_model_loads_once_across_calls(self):
        backend = SileroVADBackend()
        fake = self.fake_silero()
        load_calls = []
        fake["silero_vad"].load_silero_vad = lambda **kwargs: load_calls.append(kwargs) or object()
        with patch.dict(sys.modules, fake):
            await backend.detect(self.audio)
            await backend.detect(self.audio)
        self.assertEqual(len(load_calls), 1)
        self.assertEqual(load_calls[0]["onnx"], True)

    async def test_missing_optional_backend_is_reported(self):
        backend = SileroVADBackend()
        with patch.dict(sys.modules, {"silero_vad": None}):
            with self.assertRaises(SpeechBackendUnavailable):
                await backend.detect(self.audio)

    async def test_rejects_missing_file(self):
        backend = SileroVADBackend()
        with self.assertRaises(SpeechInputError):
            await backend.detect(self.root / "missing.wav")

    async def test_rejects_path_with_nul(self):
        backend = SileroVADBackend()
        with self.assertRaises(SpeechInputError):
            await backend.detect("bad\x00.wav")

    async def test_rejects_empty_or_too_small_file(self):
        path = self.root / "empty.wav"
        path.write_bytes(b"x" * 44)
        with self.assertRaises(SpeechInputError):
            await SileroVADBackend().detect(path)

    async def test_rejects_oversized_audio(self):
        backend = SileroVADBackend(VADConfig(max_audio_bytes=1024))
        with self.assertRaises(SpeechInputError):
            await backend.detect(self.audio)

    async def test_rejects_stereo_wav(self):
        stereo = self.root / "stereo.wav"
        write_wav(stereo, channels=2)
        with self.assertRaises(SpeechInputError):
            await SileroVADBackend().detect(stereo)

    async def test_rejects_wrong_sample_width(self):
        eight = self.root / "eight.wav"
        write_wav(eight, width=1)
        with self.assertRaises(SpeechInputError):
            await SileroVADBackend().detect(eight)

    async def test_rejects_wrong_sample_rate(self):
        eight_k = self.root / "eight-k.wav"
        write_wav(eight_k, rate=8000)
        with self.assertRaises(SpeechInputError):
            await SileroVADBackend().detect(eight_k)

    async def test_rejects_excessive_duration(self):
        long = self.root / "long.wav"
        write_wav(long, frames=32000)
        backend = SileroVADBackend(VADConfig(max_duration_seconds=1.0))
        with self.assertRaises(SpeechInputError):
            await backend.detect(long)

    async def test_rejects_malformed_silero_segment(self):
        backend = SileroVADBackend()
        with patch.dict(sys.modules, self.fake_silero(result=[{"start": 4, "end": 3}])):
            with self.assertRaises(SpeechProcessError):
                await backend.detect(self.audio)

    async def test_rejects_segments_outside_audio(self):
        backend = SileroVADBackend()
        with patch.dict(sys.modules, self.fake_silero(result=[{"start": 1, "end": 20000}])):
            with self.assertRaises(SpeechProcessError):
                await backend.detect(self.audio)

    async def test_rejects_overlapping_segments(self):
        backend = SileroVADBackend()
        segments = [{"start": 100, "end": 1000}, {"start": 900, "end": 1200}]
        with patch.dict(sys.modules, self.fake_silero(result=segments)):
            with self.assertRaises(SpeechProcessError):
                await backend.detect(self.audio)

    async def test_rejects_too_many_segments(self):
        backend = SileroVADBackend(VADConfig(max_segments=1))
        segments = [{"start": 10, "end": 100}, {"start": 200, "end": 300}]
        with patch.dict(sys.modules, self.fake_silero(result=segments)):
            with self.assertRaises(SpeechProcessError):
                await backend.detect(self.audio)

    def test_config_validation(self):
        for kwargs in (
            {"sample_rate": 44100}, {"sample_rate": 16000.0}, {"threshold": 1.2},
            {"max_segments": 0}, {"max_duration_seconds": 0.5},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(SpeechConfigurationError):
                VADConfig(**kwargs)

    def test_interval_and_result_validation(self):
        with self.assertRaises(SpeechInputError):
            SpeechInterval(20, 10, 16000)
        with self.assertRaises(SpeechInputError):
            VADResult(
                intervals=(SpeechInterval(100, 400, 16000), SpeechInterval(300, 600, 16000)),
                sample_rate=16000, audio_duration_seconds=1.0,
                input_bytes=100, processing_seconds=0.1, model="test",
            )
        with self.assertRaises(SpeechInputError):
            VADResult(
                intervals=(), sample_rate=16000.0, audio_duration_seconds=1.0,
                input_bytes=100, processing_seconds=0.1, model="test",
            )


if __name__ == "__main__":
    unittest.main()
