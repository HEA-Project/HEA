"""Pure-Python avatar mapping, viseme, asset and JSON bridge tests."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from hea.avatar import (
    AvatarAssetCatalog,
    AvatarAssetManifest,
    AvatarBackendError,
    AvatarConfigurationError,
    AvatarFrame,
    AvatarInputError,
    AvatarRenderReceipt,
    AvatarService,
    ExpressionFrame,
    ExpressionMapper,
    ExpressionSmoother,
    ExpressionSmootherConfig,
    JsonFileAvatarBackend,
    JsonFileAvatarConfig,
    Viseme,
    VisemeCue,
    VisemeTimeline,
    viseme_blend_shapes,
)
from hea.efes import AffectSnapshot, AffectVector


def snapshot(v=0.0, a=0.0, d=0.0):
    return AffectSnapshot(
        AffectVector(v, a, d),
        "2026-12-25T12:00:00+00:00",
        "synthetic.avatar.test",
    )


class AvatarCoreTests(unittest.TestCase):
    def test_neutral_mapping_is_bounded_and_typed(self):
        frame = ExpressionMapper().map(snapshot())
        self.assertIsInstance(frame, ExpressionFrame)
        self.assertTrue(all(0.0 <= value <= 1.0 for _, value in frame.blend_shapes))
        self.assertEqual(dict(frame.pose)["head_tilt_degrees"], 0.0)

    def test_extreme_affect_values_remain_within_ranges(self):
        frame = ExpressionMapper().map(snapshot(1.0, 1.0, -1.0))
        self.assertTrue(all(0.0 <= value <= 1.0 for _, value in frame.blend_shapes))
        self.assertTrue(-12.0 <= dict(frame.pose)["head_tilt_degrees"] <= 12.0)

    def test_mapper_rejects_non_snapshot(self):
        with self.assertRaises(TypeError):
            ExpressionMapper().map({"valence": 0.0})

    def test_smoother_limits_rate_of_change(self):
        mapper = ExpressionMapper()
        smoother = ExpressionSmoother(ExpressionSmootherConfig(time_constant_seconds=0.1, max_rate_per_second=1.0))
        target = mapper.map(snapshot(1.0, 1.0, 1.0))
        result = smoother.smooth(target, elapsed_seconds=0.1)
        self.assertTrue(all(value <= 0.1000001 for _, value in result.blend_shapes))

    def test_smoother_rejects_negative_or_nonfinite_delta(self):
        smoother = ExpressionSmoother()
        target = ExpressionMapper().map(snapshot())
        for delta in (-1, float("nan"), float("inf"), True):
            with self.subTest(delta=delta), self.assertRaises(AvatarInputError):
                smoother.smooth(target, elapsed_seconds=delta)

    def test_smoother_reset_returns_to_neutral_start(self):
        smoother = ExpressionSmoother(ExpressionSmootherConfig(max_rate_per_second=20.0))
        target = ExpressionMapper().map(snapshot(1.0, 1.0, 1.0))
        before = smoother.smooth(target, elapsed_seconds=1.0)
        self.assertGreater(dict(before.blend_shapes)["smile"], 0.0)
        smoother.reset()
        after = smoother.smooth(target, elapsed_seconds=0.0)
        self.assertEqual(dict(after.blend_shapes)["smile"], 0.0)

    def test_viseme_timeline_selects_interval_and_rest(self):
        timeline = VisemeTimeline((
            VisemeCue(0, 80, Viseme.MBP),
            VisemeCue(100, 200, Viseme.A),
        ))
        self.assertEqual(timeline.at(10), Viseme.MBP)
        self.assertEqual(timeline.at(99), Viseme.REST)
        self.assertEqual(timeline.at(150), Viseme.A)
        self.assertEqual(timeline.at(200), Viseme.REST)

    def test_viseme_timeline_rejects_overlapping_or_unsorted_cues(self):
        with self.assertRaises(AvatarInputError):
            VisemeTimeline((VisemeCue(0, 100, Viseme.A), VisemeCue(90, 200, Viseme.E)))
        with self.assertRaises(AvatarInputError):
            VisemeTimeline((VisemeCue(100, 200, Viseme.A), VisemeCue(0, 50, Viseme.E)))

    def test_viseme_rejects_invalid_timestamp(self):
        with self.assertRaises(AvatarInputError):
            VisemeTimeline().at(-1)

    def test_viseme_mapping_is_bounded(self):
        for viseme in Viseme:
            self.assertTrue(all(0 <= value <= 1 for value in viseme_blend_shapes(viseme).values()))
        with self.assertRaises(AvatarInputError):
            viseme_blend_shapes("A")

    def test_avatar_frame_payload_contains_only_numeric_state(self):
        expression = ExpressionMapper().map(snapshot(0.5, 0.4, -0.3))
        frame = AvatarFrame(1, 1, expression.created_at, expression.blend_shapes, expression.pose, Viseme.A)
        payload = frame.to_payload()
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["viseme"], "A")
        self.assertNotIn("text", payload)
        self.assertNotIn("transcript", payload)

    def test_json_backend_atomically_writes_private_state_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "avatar-state.json"
            expression = ExpressionMapper().map(snapshot(0.2, 0.5, 0.1))
            frame = AvatarFrame(1, 1, expression.created_at, expression.blend_shapes, expression.pose, Viseme.REST)
            backend = JsonFileAvatarBackend(JsonFileAvatarConfig(path))
            receipt = backend.apply(frame)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(receipt.sequence, 1)
            self.assertEqual(receipt.path, path)
            self.assertEqual(receipt.sha256, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(payload["sequence"], 1)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(directory).glob(".hea-avatar-*.tmp")), [])

    def test_json_backend_rejects_symlink_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text("{}", encoding="utf-8")
            link = root / "state.json"
            link.symlink_to(target.name)
            expression = ExpressionMapper().map(snapshot())
            frame = AvatarFrame(1, 1, expression.created_at, expression.blend_shapes, expression.pose, Viseme.REST)
            backend = JsonFileAvatarBackend(JsonFileAvatarConfig(link))
            with self.assertRaises(AvatarBackendError):
                backend.apply(frame)
            self.assertEqual(target.read_text(encoding="utf-8"), "{}")

    def test_json_backend_rejects_missing_parent_and_non_json_path(self):
        with tempfile.TemporaryDirectory() as directory:
            expression = ExpressionMapper().map(snapshot())
            frame = AvatarFrame(1, 1, expression.created_at, expression.blend_shapes, expression.pose, Viseme.REST)
            backend = JsonFileAvatarBackend(JsonFileAvatarConfig(Path(directory) / "missing" / "state.json"))
            with self.assertRaises(AvatarBackendError):
                backend.apply(frame)
        with self.assertRaises(AvatarConfigurationError):
            JsonFileAvatarConfig(Path("state.txt"))

    def test_json_backend_enforces_serialized_size_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            shapes = tuple((f"shape_{i:02d}", 0.5) for i in range(64))
            frame = AvatarFrame(1, 1, "2026-12-25T12:00:00+00:00", shapes, (), Viseme.REST)
            backend = JsonFileAvatarBackend(JsonFileAvatarConfig(path, max_bytes=1024))
            with self.assertRaises(AvatarBackendError):
                backend.apply(frame)
            self.assertFalse(path.exists())

    def test_asset_catalog_requires_reviewed_specific_license(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.glb"
            path.write_bytes(b"synthetic-asset")
            catalog = AvatarAssetCatalog()
            unreviewed = AvatarAssetManifest("avatar.synthetic", path, "glb", "Test Artist", "CC0-1.0", license_reviewed=False)
            with self.assertRaises(AvatarInputError):
                catalog.register(unreviewed)
            reviewed = AvatarAssetManifest("avatar.synthetic", path, "glb", "Test Artist", "CC0-1.0", license_reviewed=True)
            catalog.register(reviewed)
            self.assertEqual(catalog.get("avatar.synthetic"), reviewed)

    def test_asset_catalog_verifies_sha256_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.vrm"
            path.write_bytes(b"synthetic-vrm")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            catalog = AvatarAssetCatalog()
            valid = AvatarAssetManifest("avatar.test", path, "vrm", "Test Artist", "CC-BY-4.0", sha256=digest, license_reviewed=True)
            catalog.register(valid)
            with self.assertRaises(AvatarInputError):
                catalog.register(valid)
            invalid = AvatarAssetManifest("avatar.other", path, "vrm", "Test Artist", "CC-BY-4.0", sha256="0" * 64, license_reviewed=True)
            with self.assertRaises(AvatarInputError):
                catalog.register(invalid)


class AvatarServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_applies_frame_and_returns_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            class CaptureBackend:
                def apply(self, frame):
                    path = Path(directory) / "state.json"
                    payload = json.dumps(frame.to_payload()).encode()
                    path.write_bytes(payload)
                    return AvatarRenderReceipt(path, frame.sequence, len(payload), hashlib.sha256(payload).hexdigest())

            service = AvatarService(CaptureBackend())
            frame, receipt = await service.apply(snapshot(0.4, 0.7, 0.3), elapsed_seconds=0.25, viseme=Viseme.E)
            self.assertEqual(frame.sequence, 1)
            self.assertEqual(receipt.sequence, 1)
            self.assertEqual(frame.viseme, Viseme.E)

    async def test_service_serializes_sequence_numbers(self):
        class CaptureBackend:
            def apply(self, frame):
                raw = json.dumps(frame.to_payload()).encode()
                return AvatarRenderReceipt(Path("state.json"), frame.sequence, len(raw), hashlib.sha256(raw).hexdigest())

        service = AvatarService(CaptureBackend())
        first, second = await asyncio.gather(
            service.apply(snapshot(0.1, 0.2, 0.0)),
            service.apply(snapshot(0.2, 0.3, 0.0)),
        )
        self.assertEqual((first[0].sequence, second[0].sequence), (1, 2))


if __name__ == "__main__":
    unittest.main()
