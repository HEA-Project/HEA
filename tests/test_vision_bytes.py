from __future__ import annotations

from io import BytesIO
import unittest

from hea.vision import (
    PillowImageLoader, VisionImageConfig, VisionResult, VisionService,
    VisionInputError,
)


def image_bytes(width=48, height=32):
    from PIL import Image
    output = BytesIO()
    Image.new("RGBA", (width, height), (20, 40, 60, 128)).save(output, format="PNG")
    return output.getvalue()


class FakeVisionBackend:
    def __init__(self):
        self.calls = []

    async def analyze(self, image, prompt):
        self.calls.append((image, prompt))
        return VisionResult(
            text="Synthetic scene description",
            model="fake-local-vlm",
            input_bytes=image.original_bytes,
            width=image.width,
            height=image.height,
            processing_seconds=0.001,
        )


class VisionBytesTests(unittest.IsolatedAsyncioTestCase):
    async def test_loader_normalizes_bytes_in_memory(self):
        raw = image_bytes()
        prepared = PillowImageLoader().load_bytes(raw)
        self.assertEqual(prepared.mime_type, "image/jpeg")
        self.assertEqual((prepared.width, prepared.height), (48, 32))
        self.assertEqual(prepared.original_bytes, len(raw))
        self.assertTrue(prepared.data.startswith(b"\xff\xd8"))

    async def test_vision_service_analyzes_bytes_without_a_file(self):
        backend = FakeVisionBackend()
        service = VisionService(backend)
        raw = image_bytes()
        result = await service.analyze_bytes(raw, "Describe this synthetic frame.")
        self.assertEqual(result.text, "Synthetic scene description")
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(backend.calls[0][1], "Describe this synthetic frame.")
        self.assertEqual(backend.calls[0][0].original_bytes, len(raw))

    async def test_byte_loader_rejects_oversized_input(self):
        loader = PillowImageLoader(VisionImageConfig(max_input_bytes=1024))
        with self.assertRaises(VisionInputError):
            loader.load_bytes(b"x" * 1025)

    async def test_byte_loader_rejects_invalid_image(self):
        with self.assertRaises(VisionInputError):
            PillowImageLoader().load_bytes(b"not-an-image")


if __name__ == "__main__":
    unittest.main()
