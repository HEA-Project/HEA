from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import logging
import unittest

from hea.desktop.lm import (
    LorkspaceModule, WorkspaceArea, WorkspaceBackendError,
    WorkspaceConfig, WorkspacePermissionError, WorkspaceRect,
)


class FakeCaptureBackend:
    def __init__(self, image: bytes):
        self.image = image
        self.rects = []

    def capture(self, rect):
        self.rects.append(rect)
        return self.image


def png_bytes(width=32, height=24):
    from PIL import Image
    output = BytesIO()
    Image.new("RGBA", (width, height), (12, 34, 56, 120)).save(output, format="PNG")
    return output.getvalue()


class FakeContext:
    logger = logging.getLogger("test.desktop.lm")


class LorkspaceModuleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        self.tick = [10.0]
        self.area = WorkspaceArea("main", WorkspaceRect(0, 0, 640, 480))
        self.backend = FakeCaptureBackend(png_bytes())
        self.config = WorkspaceConfig(
            workspace_id="linux:hyprland:main",
            areas=(self.area,),
            enabled=True,
            minimum_capture_interval_seconds=0.5,
        )
        self.module = LorkspaceModule(
            self.config, self.backend,
            clock=lambda: self.now,
            monotonic=lambda: self.tick[0],
        )

    async def asyncSetUp(self):
        await self.module.start(FakeContext())

    async def test_capture_is_normalized_and_metadata_excludes_pixels(self):
        frame = self.module.capture("main")
        self.assertEqual(frame.mime_type, "image/jpeg")
        self.assertEqual((frame.width, frame.height), (32, 24))
        self.assertTrue(frame.image_bytes.startswith(b"\xff\xd8"))
        self.assertNotIn("image_bytes", frame.metadata())
        self.assertEqual(frame.metadata()["image_size_bytes"], len(frame.image_bytes))
        self.assertEqual(self.backend.rects, [self.area.rect])

    async def test_unknown_area_is_rejected_before_backend(self):
        with self.assertRaises(WorkspacePermissionError):
            self.module.capture("unassigned")
        self.assertEqual(self.backend.rects, [])

    async def test_capture_rate_limit_is_enforced(self):
        self.module.capture("main")
        with self.assertRaises(WorkspacePermissionError):
            self.module.capture("main")
        self.tick[0] += 0.5
        self.module.capture("main")
        self.assertEqual(len(self.backend.rects), 2)

    async def test_capture_requires_enabled_configuration(self):
        disabled = LorkspaceModule(
            WorkspaceConfig("w", (self.area,), enabled=False), self.backend
        )
        await disabled.start(FakeContext())
        with self.assertRaises(WorkspacePermissionError):
            disabled.capture("main")

    async def test_capture_requires_running_module(self):
        await self.module.stop()
        with self.assertRaises(WorkspacePermissionError):
            self.module.capture("main")

    async def test_malformed_image_is_rejected(self):
        broken = LorkspaceModule(self.config, FakeCaptureBackend(b"not an image"))
        await broken.start(FakeContext())
        with self.assertRaises(WorkspaceBackendError):
            broken.capture("main")

    async def test_negative_origin_is_supported(self):
        rect = WorkspaceRect(-1920, -100, 1920, 1080)
        self.assertTrue(rect.contains(-1, 0))
        self.assertFalse(rect.contains(0, 0))

    async def test_unknown_area_not_in_configuration(self):
        with self.assertRaises(WorkspacePermissionError):
            self.config.area("other")


if __name__ == "__main__":
    unittest.main()
