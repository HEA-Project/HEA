from __future__ import annotations

import os
import subprocess
from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import wave
import sys

from hea.speech import (
    PiperBackend,
    PiperConfig,
    SpeechBackendUnavailable,
    SpeechConfigurationError,
    SpeechInputError,
    SpeechProcessError,
    WhisperCppBackend,
    WhisperCppConfig,
)


def make_executable(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env python3\n" + textwrap.dedent(body), encoding="utf-8")
    path.chmod(0o755)
    return path


def make_wav(path: Path, *, frames: int = 800, sample_rate: int = 16000) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(b"\x00\x00" * frames)


class WhisperCppBackendTests(unittest.IsolatedAsyncioTestCase):
    async def test_transcribes_audio_file_using_argument_array(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"synthetic model")
            audio = root / "speech.wav"
            audio.write_bytes(b"synthetic audio")
            executable = make_executable(root / "fake-whisper", """
                import pathlib, sys
                args = sys.argv[1:]
                prefix = pathlib.Path(args[args.index('-of') + 1])
                prefix.with_suffix('.txt').write_text('Hola desde una prueba.', encoding='utf-8')
            """)
            backend = WhisperCppBackend(WhisperCppConfig(
                executable=str(executable), model_path=model, language="es", threads=1
            ))
            transcript = await backend.transcribe(audio)
            self.assertEqual(transcript.text, "Hola desde una prueba.")
            self.assertEqual(transcript.language_hint, "es")
            self.assertEqual(transcript.input_bytes, audio.stat().st_size)
            self.assertEqual(transcript.model, "model.bin")

    async def test_rejects_unsupported_audio_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.aac"
            audio.write_bytes(b"audio")
            backend = WhisperCppBackend(WhisperCppConfig(model_path=model))
            with self.assertRaises(SpeechInputError):
                await backend.transcribe(audio)

    async def test_rejects_audio_over_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.wav"
            audio.write_bytes(b"x" * 2048)
            backend = WhisperCppBackend(WhisperCppConfig(model_path=model, max_audio_bytes=1024))
            with self.assertRaises(SpeechInputError):
                await backend.transcribe(audio)

    async def test_missing_executable_is_reported_cleanly(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.wav"
            audio.write_bytes(b"audio")
            backend = WhisperCppBackend(WhisperCppConfig(executable="hea-no-such-whisper", model_path=model))
            with self.assertRaises(SpeechBackendUnavailable):
                await backend.transcribe(audio)

    async def test_child_process_does_not_inherit_pythonpath_proxy_or_loader_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.wav"
            audio.write_bytes(b"audio")
            executable = make_executable(root / "fake-whisper-env", """
                import json, os, pathlib, sys
                args = sys.argv[1:]
                prefix = pathlib.Path(args[args.index('-of') + 1])
                data = {key: os.environ.get(key) for key in ('PYTHONPATH', 'HTTPS_PROXY', 'LD_PRELOAD', 'PYTHONNOUSERSITE')}
                prefix.with_suffix('.txt').write_text(json.dumps(data), encoding='utf-8')
            """)
            backend = WhisperCppBackend(WhisperCppConfig(executable=str(executable), model_path=model))
            with patch.dict(os.environ, {
                "PYTHONPATH": "injected-python-path",
                "HTTPS_PROXY": "http://proxy.invalid:8080",
                "LD_PRELOAD": "/tmp/injected-loader.so",
            }, clear=False):
                transcript = await backend.transcribe(audio)
            import json
            child_env = json.loads(transcript.text)
            self.assertIsNone(child_env["PYTHONPATH"])
            self.assertIsNone(child_env["HTTPS_PROXY"])
            self.assertIsNone(child_env["LD_PRELOAD"])
            self.assertEqual(child_env["PYTHONNOUSERSITE"], "1")

    async def test_nonzero_process_exit_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.wav"
            audio.write_bytes(b"audio")
            executable = make_executable(root / "fake-whisper-fail", "raise SystemExit(7)\n")
            backend = WhisperCppBackend(WhisperCppConfig(executable=str(executable), model_path=model))
            with self.assertRaises(SpeechProcessError):
                await backend.transcribe(audio)

    async def test_rejects_invalid_language_and_thread_config(self):
        with self.assertRaises(SpeechConfigurationError):
            WhisperCppConfig(language=";rm")
        with self.assertRaises(SpeechConfigurationError):
            WhisperCppConfig(threads=0)

    async def test_child_stdout_and_stderr_are_not_buffered_in_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "model.bin"
            model.write_bytes(b"model")
            audio = root / "speech.wav"
            audio.write_bytes(b"audio")
            executable = make_executable(root / "fake-whisper-no-output", """
                import pathlib, sys
                args = sys.argv[1:]
                prefix = pathlib.Path(args[args.index('-of') + 1])
                print('x' * 100000)
                print('y' * 100000, file=sys.stderr)
                prefix.with_suffix('.txt').write_text('bounded output', encoding='utf-8')
            """)
            backend = WhisperCppBackend(WhisperCppConfig(
                executable=str(executable), model_path=model
            ))
            with patch(
                "hea.speech.backends.subprocess.run",
                wraps=subprocess.run,
            ) as run_mock:
                transcript = await backend.transcribe(audio)
            self.assertEqual(transcript.text, "bounded output")
            self.assertIs(run_mock.call_args.kwargs["stdout"], subprocess.DEVNULL)
            self.assertIs(run_mock.call_args.kwargs["stderr"], subprocess.DEVNULL)


class PiperBackendTests(unittest.IsolatedAsyncioTestCase):
    async def test_synthesizes_wav_with_shell_metacharacters_as_plain_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"synthetic voice")
            marker = root / "should-not-exist"
            fake_python = make_executable(root / "fake-python", """
                import pathlib, sys, wave
                args = sys.argv[1:]
                output = pathlib.Path(args[args.index('-f') + 1])
                text = args[-1]
                with wave.open(str(output), 'wb') as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(b'\\x00\\x00' * 1600)
                pathlib.Path(%r).write_text(text, encoding='utf-8')
            """ % str(root / "captured-text"))
            output = root / "speech-out.wav"
            content = f"texto; no ejecutar: touch {marker}"
            backend = PiperBackend(PiperConfig(python_executable=str(fake_python), model_path=model))
            artifact = await backend.synthesize(content, output)
            self.assertTrue(output.is_file())
            self.assertFalse(marker.exists())
            self.assertEqual((root / "captured-text").read_text(encoding="utf-8"), content)
            self.assertEqual(artifact.sample_rate, 16000)
            self.assertEqual(artifact.channels, 1)
            self.assertAlmostEqual(artifact.duration_seconds, 0.1, places=3)

    async def test_refuses_to_overwrite_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            output = root / "existing.wav"
            output.write_bytes(b"keep")
            backend = PiperBackend(PiperConfig(model_path=model))
            with self.assertRaises(SpeechInputError):
                await backend.synthesize("hello", output)
            self.assertEqual(output.read_bytes(), b"keep")

    async def test_rejects_non_wav_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            backend = PiperBackend(PiperConfig(model_path=model))
            with self.assertRaises(SpeechInputError):
                await backend.synthesize("hello", root / "output.mp3")

    async def test_rejects_oversized_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            backend = PiperBackend(PiperConfig(model_path=model, max_text_bytes=4))
            with self.assertRaises(SpeechInputError):
                await backend.synthesize("texto demasiado largo", root / "out.wav")

    async def test_rejects_invalid_wav_generated_by_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            fake_python = make_executable(root / "fake-python", """
                import pathlib, sys
                args = sys.argv[1:]
                pathlib.Path(args[args.index('-f') + 1]).write_bytes(b'not a wav file')
            """)
            backend = PiperBackend(PiperConfig(python_executable=str(fake_python), model_path=model))
            with self.assertRaises(SpeechProcessError):
                await backend.synthesize("hello", root / "out.wav")
            self.assertFalse((root / "out.wav").exists())

    async def test_rejects_text_containing_nul(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            backend = PiperBackend(PiperConfig(model_path=model))
            with self.assertRaises(SpeechInputError):
                await backend.synthesize("hello\x00world", root / "out.wav")

    async def test_reports_missing_output_from_successful_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            fake_python = make_executable(root / "fake-python", "pass\n")
            backend = PiperBackend(PiperConfig(python_executable=str(fake_python), model_path=model))
            with self.assertRaises(SpeechProcessError):
                await backend.synthesize("hello", root / "out.wav")
            self.assertFalse((root / "out.wav").exists())

    async def test_requires_existing_parent_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"voice")
            backend = PiperBackend(PiperConfig(model_path=model))
            with self.assertRaises(SpeechInputError):
                await backend.synthesize("hello", root / "missing" / "out.wav")

    async def test_rejects_invalid_configuration(self):
        with self.assertRaises(SpeechConfigurationError):
            PiperConfig(timeout_seconds=0)
        with self.assertRaises(SpeechConfigurationError):
            PiperConfig(max_text_bytes=0)


if __name__ == "__main__":
    unittest.main()
