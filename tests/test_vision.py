"""Local image normalization and loopback VLM adapter tests."""
from __future__ import annotations

import asyncio
import base64
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest

from hea.vision import (
    LlamaCppVisionBackend,
    LlamaCppVisionConfig,
    PillowImageLoader,
    PreparedImage,
    VisionBackendError,
    VisionConfigurationError,
    VisionImageConfig,
    VisionInputError,
    VisionResult,
    VisionService,
)

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    Image = None
    PIL_AVAILABLE = False


class _ResponseHandler(BaseHTTPRequestHandler):
    response_body = json.dumps({"choices": [{"message": {"content": "A small blue square on a white background."}}]}).encode()
    response_status = 200
    response_location = None
    captured = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        type(self).captured.append(raw)
        self.send_response(type(self).response_status)
        if type(self).response_location:
            self.send_header("Location", type(self).response_location)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(type(self).response_body)

    def log_message(self, *_args):
        return


class LocalServer:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _ResponseHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        _ResponseHandler.captured = []
        _ResponseHandler.response_body = json.dumps({"choices": [{"message": {"content": "A small blue square on a white background."}}]}).encode()
        _ResponseHandler.response_status = 200
        _ResponseHandler.response_location = None
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"
        return self

    def __exit__(self, *_args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def fake_image() -> PreparedImage:
    return PreparedImage(
        data=b"\xff\xd8\xffsynthetic-jpeg-bytes",
        mime_type="image/jpeg",
        width=64,
        height=48,
        original_bytes=512,
        original_format="PNG",
    )


class VisionConfigurationTests(unittest.TestCase):
    def test_loopback_endpoint_accepts_ipv4_and_localhost(self):
        LlamaCppVisionConfig(endpoint="http://127.0.0.1:8080/v1/chat/completions")
        LlamaCppVisionConfig(endpoint="http://localhost:8080/v1/chat/completions")
        LlamaCppVisionConfig(endpoint="http://[::1]:8080/v1/chat/completions")

    def test_external_and_malformed_endpoints_are_rejected(self):
        for endpoint in (
            "https://127.0.0.1:8080/v1/chat/completions",
            "http://example.com/v1/chat/completions",
            "http://localhost.evil.test:8080/v1/chat/completions",
            "http://user:pass@127.0.0.1:8080/v1/chat/completions",
            "http://127.0.0.1:8080/v1/chat/completions?redirect=1",
            "http://127.0.0.1:8080/v1/completions",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(VisionConfigurationError):
                LlamaCppVisionConfig(endpoint=endpoint)

    def test_limits_reject_bool_nan_and_out_of_range_values(self):
        with self.assertRaises(VisionConfigurationError):
            VisionImageConfig(max_pixels=True)
        with self.assertRaises(VisionConfigurationError):
            VisionImageConfig(jpeg_quality=99)
        with self.assertRaises(VisionConfigurationError):
            LlamaCppVisionConfig(timeout_seconds=float("nan"))
        with self.assertRaises(VisionConfigurationError):
            LlamaCppVisionConfig(max_tokens=2048)


class VisionTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_sends_multimodal_data_uri_to_loopback_without_tools(self):
        with LocalServer() as server:
            backend = LlamaCppVisionBackend(LlamaCppVisionConfig(endpoint=server.url, model="fixture-vlm"))
            result = await backend.analyze(fake_image(), "Describe the picture.")
            request = json.loads(_ResponseHandler.captured[0])
            self.assertEqual(result.text, "A small blue square on a white background.")
            self.assertTrue(result.untrusted)
            self.assertEqual(result.model, "fixture-vlm")
            self.assertNotIn("tools", request)
            user_content = request["messages"][1]["content"]
            self.assertEqual(user_content[0]["text"], "Describe the picture.")
            data_uri = user_content[1]["image_url"]["url"]
            self.assertTrue(data_uri.startswith("data:image/jpeg;base64,"))
            self.assertEqual(base64.b64decode(data_uri.split(",", 1)[1]), fake_image().data)
            system = request["messages"][0]["content"]
            self.assertIn("untrusted data", system)
            self.assertIn("Do not identify people", system)

    async def test_prompt_rejects_nul_and_oversized_values(self):
        backend = LlamaCppVisionBackend()
        for prompt in ("bad\x00prompt", "x" * 4001, " "):
            with self.subTest(prompt_length=len(prompt)), self.assertRaises(VisionInputError):
                await backend.analyze(fake_image(), prompt)

    async def test_redirect_is_not_followed(self):
        with LocalServer() as server:
            _ResponseHandler.response_status = 302
            _ResponseHandler.response_location = "http://127.0.0.1:9/anything"
            backend = LlamaCppVisionBackend(LlamaCppVisionConfig(endpoint=server.url))
            with self.assertRaises(VisionBackendError):
                await backend.analyze(fake_image(), "Describe it")
            self.assertEqual(len(_ResponseHandler.captured), 1)

    async def test_invalid_json_response_is_rejected(self):
        with LocalServer() as server:
            _ResponseHandler.response_body = b"not-json"
            backend = LlamaCppVisionBackend(LlamaCppVisionConfig(endpoint=server.url))
            with self.assertRaises(VisionBackendError):
                await backend.analyze(fake_image(), "Describe it")

    async def test_missing_or_oversized_content_is_rejected(self):
        with LocalServer() as server:
            _ResponseHandler.response_body = json.dumps({"choices": [{"message": {"content": " "}}]}).encode()
            backend = LlamaCppVisionBackend(LlamaCppVisionConfig(endpoint=server.url))
            with self.assertRaises(VisionBackendError):
                await backend.analyze(fake_image(), "Describe it")
            _ResponseHandler.response_body = json.dumps({"choices": [{"message": {"content": "x" * 9000}}]}).encode()
            with self.assertRaises(VisionBackendError):
                await backend.analyze(fake_image(), "Describe it")

    async def test_oversized_http_response_is_rejected(self):
        with LocalServer() as server:
            _ResponseHandler.response_body = b"x" * 4096
            backend = LlamaCppVisionBackend(LlamaCppVisionConfig(endpoint=server.url, max_response_bytes=1024))
            with self.assertRaises(VisionBackendError):
                await backend.analyze(fake_image(), "Describe it")


@unittest.skipUnless(PIL_AVAILABLE, "install HEA[vision-image] to run Pillow image-loader tests")
class PillowImageLoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def _write_png(self, path: Path, size=(64, 48), *, metadata: bool = False):
        img = Image.new("RGB", size, (15, 80, 190))
        kwargs = {}
        if metadata:
            exif = Image.Exif()
            exif[270] = "synthetic metadata should be removed"
            kwargs["exif"] = exif
        img.save(path, format="PNG", **kwargs)

    def test_load_normalizes_png_to_jpeg_and_strips_metadata(self):
        path = self.root / "source.png"
        self._write_png(path, metadata=True)
        prepared = PillowImageLoader().load(path)
        self.assertEqual(prepared.mime_type, "image/jpeg")
        self.assertEqual(prepared.original_format, "PNG")
        self.assertLessEqual(prepared.width, 2048)
        with Image.open(io.BytesIO(prepared.data)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertFalse(image.getexif())

    def test_image_is_resized_to_max_dimension(self):
        path = self.root / "large.png"
        self._write_png(path, size=(500, 250))
        prepared = PillowImageLoader(VisionImageConfig(max_dimension=128)).load(path)
        self.assertEqual((prepared.width, prepared.height), (128, 64))

    def test_rejects_large_pixels_and_large_input_file(self):
        path = self.root / "large.png"
        self._write_png(path, size=(200, 200))
        path.write_bytes(path.read_bytes() + (b"\x00" * 2048))
        with self.assertRaises(VisionInputError):
            PillowImageLoader(VisionImageConfig(max_pixels=10_000)).load(path)
        with self.assertRaises(VisionInputError):
            PillowImageLoader(VisionImageConfig(max_input_bytes=1024)).load(path)

    def test_rejects_symlink_and_animated_images(self):
        path = self.root / "source.png"
        self._write_png(path)
        link = self.root / "link.png"
        link.symlink_to(path)
        with self.assertRaises(VisionInputError):
            PillowImageLoader().load(link)
        gif = self.root / "animated.gif"
        first = Image.new("RGB", (16, 16), "red")
        second = Image.new("RGB", (16, 16), "blue")
        first.save(gif, save_all=True, append_images=[second], duration=100, loop=0)
        with self.assertRaises(VisionInputError):
            PillowImageLoader().load(gif)

    def test_rejects_unsupported_or_corrupt_images(self):
        path = self.root / "bad.bin"
        path.write_bytes(b"not an image")
        with self.assertRaises(VisionInputError):
            PillowImageLoader().load(path)
        bmp = self.root / "image.bmp"
        Image.new("RGB", (8, 8)).save(bmp, format="BMP")
        with self.assertRaises(VisionInputError):
            PillowImageLoader().load(bmp)

    def test_service_returns_untrusted_result_without_persisting_image(self):
        path = self.root / "image.png"
        self._write_png(path)
        class Backend:
            async def analyze(self, image, prompt):
                return VisionResult("A blue square.", "mock-vlm", image.original_bytes, image.width, image.height, 0.02)
        result = asyncio.run(VisionService(Backend()).analyze_file(path))
        self.assertTrue(result.untrusted)
        self.assertEqual(result.text, "A blue square.")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["image.png"])


if __name__ == "__main__":
    unittest.main()
