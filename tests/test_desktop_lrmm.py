from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import logging
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from hea.desktop.lm import LorkspaceModule, WorkspaceArea, WorkspaceConfig, WorkspaceFrame, WorkspaceRect
from hea.desktop.lrmm import (
    CursorConfig, CursorOutsideAssignedAreaError, CursorPermissionError,
    CursorTheme, CursorThemeError, HyprlandCursorBackend, LRMM,
)


class FakeCaptureBackend:
    def capture(self, rect):
        return b"unused"


class FakeCursorBackend:
    def __init__(self, x=10, y=10):
        self.x, self.y = x, y
        self.moves = []

    def get_position(self):
        return self.x, self.y

    def move_to(self, x, y):
        self.moves.append((x, y))
        self.x, self.y = x, y


class FakeContext:
    logger = logging.getLogger("test.desktop.lrmm")


class LRMMTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.area = WorkspaceArea("main", WorkspaceRect(0, 0, 100, 100))
        self.lm = LorkspaceModule(
            WorkspaceConfig("test-workspace", (self.area,), enabled=False),
            FakeCaptureBackend(),
        )
        await self.lm.start(FakeContext())
        self.tick = [5.0]
        self.backend = FakeCursorBackend()
        self.assets = Path(__file__).resolve().parents[1] / "assets" / "lrmm"
        self.theme = CursorTheme(self.assets)

    async def make_lrmm(self, config=None):
        module = LRMM(
            self.lm, self.backend, config,
            theme=self.theme,
            clock=lambda: datetime(2026, 12, 28, tzinfo=timezone.utc),
            monotonic=lambda: self.tick[0],
        )
        await module.start(FakeContext())
        return module

    async def test_observation_is_disabled_by_default(self):
        module = await self.make_lrmm()
        with self.assertRaises(CursorPermissionError):
            module.observe()

    async def test_observation_requires_assigned_area(self):
        module = await self.make_lrmm(CursorConfig(enabled=True))
        self.backend.x, self.backend.y = 101, 10
        with self.assertRaises(CursorOutsideAssignedAreaError):
            module.observe()

    async def test_observation_returns_area_scoped_snapshot(self):
        module = await self.make_lrmm(CursorConfig(enabled=True))
        result = module.observe()
        self.assertEqual((result.x, result.y), (10, 10))
        self.assertEqual(result.area_id, "main")
        self.assertEqual(result.workspace_id, "test-workspace")

    async def test_cursor_maps_to_normalized_frame_coordinates(self):
        module = await self.make_lrmm(CursorConfig(enabled=True))
        from hea.desktop.lm import WorkspaceFrame
        frame = WorkspaceFrame(
            frame_id="frame:mapping",
            workspace_id="test-workspace",
            area_id="main",
            captured_at=datetime(2026, 12, 28, tzinfo=timezone.utc),
            image_bytes=b"not-decoded-by-mapper",
            mime_type="image/jpeg",
            width=200,
            height=50,
        )
        sample = module.observe()
        mapped = module.map_to_frame(frame, sample)
        self.assertEqual((mapped.x_px, mapped.y_px), (20, 5))
        self.assertAlmostEqual(mapped.normalized_x, 0.1)
        self.assertAlmostEqual(mapped.normalized_y, 0.1)
        self.assertEqual(mapped.frame_id, frame.frame_id)
        self.assertAlmostEqual(mapped.frame_time_delta_ms, 0.0)

    async def test_cursor_history_is_opt_in_and_bounded(self):
        module = await self.make_lrmm(CursorConfig(enabled=True, history_capacity=2))
        from datetime import timedelta
        current = [datetime(2026, 12, 28, tzinfo=timezone.utc)]
        module._clock = lambda: current[0]
        module.observe()
        self.backend.x, self.backend.y = 20, 10
        current[0] += timedelta(seconds=1)
        module.observe()
        self.backend.x, self.backend.y = 20, 20
        current[0] += timedelta(seconds=1)
        module.observe()
        self.assertEqual(len(module.history.samples), 2)
        summary = module.motion_summary()
        self.assertEqual(summary.sample_count, 2)
        self.assertAlmostEqual(summary.path_length_pixels, 10.0)
        self.assertAlmostEqual(summary.elapsed_seconds, 1.0)
        self.assertAlmostEqual(summary.average_speed_pixels_per_second, 10.0)
        module.clear_history()
        self.assertEqual(module.motion_summary().sample_count, 0)

    async def test_cursor_history_disabled_by_default(self):
        module = await self.make_lrmm(CursorConfig(enabled=True))
        with self.assertRaises(CursorPermissionError):
            module.motion_summary()

    async def test_movement_is_disabled_by_default(self):
        module = await self.make_lrmm(CursorConfig(enabled=True))
        with self.assertRaises(CursorPermissionError):
            module.move_to(20, 20, area_id="main")
        self.assertEqual(self.backend.moves, [])

    async def test_movement_requires_explicit_permission_and_is_bounded(self):
        module = await self.make_lrmm(CursorConfig(enabled=True, allow_movement=True))
        result = module.move_to(75, 80, area_id="main", icon_name="hand1")
        self.assertEqual((result.x, result.y), (75, 80))
        self.assertEqual(self.backend.moves, [(75, 80)])
        with self.assertRaises(CursorOutsideAssignedAreaError):
            module.move_to(100, 100, area_id="main")
        self.assertEqual(len(self.backend.moves), 1)

    async def test_movement_rate_limit(self):
        module = await self.make_lrmm(CursorConfig(enabled=True, allow_movement=True))
        module.move_to(20, 20, area_id="main")
        with self.assertRaises(CursorPermissionError):
            module.move_to(30, 30, area_id="main")
        self.tick[0] += 0.125
        module.move_to(30, 30, area_id="main")
        self.assertEqual(len(self.backend.moves), 2)

    async def test_annotate_frame_overlays_cursor_only_in_its_assigned_area(self):
        from PIL import Image
        module = await self.make_lrmm(CursorConfig(enabled=True))
        output = BytesIO()
        Image.new("RGB", (100, 100), (240, 240, 240)).save(output, format="JPEG")
        frame = WorkspaceFrame(
            frame_id="frame:source",
            workspace_id="test-workspace",
            area_id="main",
            captured_at=datetime(2026, 12, 28, tzinfo=timezone.utc),
            image_bytes=output.getvalue(),
            mime_type="image/jpeg",
            width=100,
            height=100,
            capture_duration_ms=12.5,
            privacy_masks_applied=("mask:one",),
        )
        annotated = module.annotate_frame(frame, icon_name="left_ptr")
        self.assertNotEqual(annotated.frame_id, frame.frame_id)
        self.assertNotEqual(annotated.image_bytes, frame.image_bytes)
        self.assertEqual((annotated.width, annotated.height), (100, 100))
        self.assertEqual(annotated.capture_duration_ms, 12.5)
        self.assertEqual(annotated.privacy_masks_applied, ("mask:one",))

    async def test_cursor_overlay_respects_lm_privacy_masks(self):
        from hea.desktop.lm import WorkspacePrivacyMask
        area = WorkspaceArea(
            "main",
            WorkspaceRect(0, 0, 100, 100),
            privacy_masks=(WorkspacePrivacyMask("mask:private", 0.2, 0.2, 0.6, 0.6),),
        )
        lm = LorkspaceModule(
            WorkspaceConfig("test-workspace", (area,), enabled=False),
            FakeCaptureBackend(),
        )
        await lm.start(FakeContext())
        backend = FakeCursorBackend(50, 50)
        module = LRMM(lm, backend, CursorConfig(enabled=True), theme=self.theme)
        await module.start(FakeContext())
        from PIL import Image
        output = BytesIO()
        Image.new("RGB", (100, 100), (240, 240, 240)).save(output, format="JPEG")
        frame = WorkspaceFrame(
            frame_id="frame:masked",
            workspace_id="test-workspace",
            area_id="main",
            captured_at=datetime(2026, 12, 28, tzinfo=timezone.utc),
            image_bytes=output.getvalue(),
            mime_type="image/jpeg",
            width=100,
            height=100,
            privacy_masks_applied=("mask:private",),
        )
        self.assertIs(module.annotate_frame(frame), frame)

    async def test_annotate_frame_does_not_expose_cursor_outside_assigned_areas(self):
        from PIL import Image
        module = await self.make_lrmm(CursorConfig(enabled=True))
        output = BytesIO()
        Image.new("RGB", (100, 100), (240, 240, 240)).save(output, format="JPEG")
        frame = WorkspaceFrame(
            frame_id="frame:source",
            workspace_id="test-workspace",
            area_id="main",
            captured_at=datetime(2026, 12, 28, tzinfo=timezone.utc),
            image_bytes=output.getvalue(),
            mime_type="image/jpeg",
            width=100,
            height=100,
        )
        self.backend.x, self.backend.y = 150, 150
        self.assertIs(module.annotate_frame(frame), frame)

    async def test_theme_resolves_bundled_bibata_assets(self):
        path = self.theme.resolve("left_ptr")
        self.assertTrue(path.is_file())
        self.assertEqual(path.suffix, ".png")

    async def test_default_theme_finds_repository_assets(self):
        self.assertTrue(CursorTheme().resolve("left_ptr").is_file())

    async def test_theme_rejects_unlisted_asset_names(self):
        with self.assertRaises(CursorThemeError):
            self.theme.resolve("../../LICENSE")

    def test_hyprland_backend_uses_json_flag_before_cursorpos(self):
        backend = HyprlandCursorBackend()
        completed = subprocess.CompletedProcess(
            args=["hyprctl"], returncode=0, stdout='{"x":12,"y":34}', stderr=""
        )
        with patch.dict("os.environ", {"WAYLAND_DISPLAY": "wayland-test"}):
            with patch("hea.desktop.lrmm.shutil.which", return_value="/usr/bin/hyprctl"):
                with patch("hea.desktop.lrmm.subprocess.run", return_value=completed) as run:
                    self.assertEqual(backend.get_position(), (12, 34))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/hyprctl", "-j", "cursorpos"])

    def test_hyprland_backend_uses_fixed_move_dispatcher(self):
        backend = HyprlandCursorBackend()
        completed = subprocess.CompletedProcess(
            args=["hyprctl"], returncode=0, stdout="", stderr=""
        )
        with patch.dict("os.environ", {"WAYLAND_DISPLAY": "wayland-test"}):
            with patch("hea.desktop.lrmm.shutil.which", return_value="/usr/bin/hyprctl"):
                with patch("hea.desktop.lrmm.subprocess.run", return_value=completed) as run:
                    backend.move_to(20, 30)
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/hyprctl", "dispatch", "movecursor", "20", "30"],
        )

    async def test_lrmm_requires_lm_to_be_running(self):
        await self.lm.stop()
        module = LRMM(
            self.lm, self.backend, CursorConfig(enabled=True), theme=self.theme
        )
        with self.assertRaises(CursorPermissionError):
            await module.start(FakeContext())


if __name__ == "__main__":
    unittest.main()
