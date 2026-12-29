"""Lorkspace Module (LM): explicit, bounded desktop/workspace observation.

LM captures only caller-selected, pre-authorized rectangular work areas. It
has no background capture loop, filesystem persistence, network client,
keyboard input or pointer control. Captures are normalized in memory.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import hashlib
import math
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import time
from typing import Protocol, runtime_checkable
from uuid import uuid4
import warnings


class WorkspaceError(RuntimeError):
    """Base error for Lorkspace operations."""


class WorkspaceConfigurationError(WorkspaceError, ValueError):
    """Invalid workspace configuration or geometry."""


class WorkspacePermissionError(WorkspaceError):
    """Capture is disabled or the requested area is not assigned."""


class WorkspaceBackendError(WorkspaceError):
    """The operating-system capture backend failed."""


class WorkspaceDependencyError(WorkspaceError):
    """An optional image or capture dependency is unavailable."""


def _identifier(value: object, field: str) -> str:
    import re
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}", value):
        raise WorkspaceConfigurationError(f"{field} must be a safe identifier")
    return value


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise WorkspaceConfigurationError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class WorkspaceRect:
    """Absolute desktop coordinates; negative origins support left/upper monitors."""
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        for name in ("x", "y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not -32768 <= value <= 32768:
                raise WorkspaceConfigurationError(f"{name} must be an integer in [-32768, 32768]")
        for name in ("width", "height"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 16384:
                raise WorkspaceConfigurationError(f"{name} must be an integer in [1, 16384]")
        if self.x + self.width > 32768 or self.y + self.height > 32768:
            raise WorkspaceConfigurationError("workspace rectangle exceeds coordinate limits")

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def to_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}


@dataclass(frozen=True, slots=True)
class WorkspacePrivacyMask:
    """Solid privacy mask expressed in normalized coordinates within one area."""

    mask_id: str
    x: float
    y: float
    width: float
    height: float
    fill_color: tuple[int, int, int] = (12, 14, 20)

    def __post_init__(self) -> None:
        object.__setattr__(self, "mask_id", _identifier(self.mask_id, "mask_id"))
        for name in ("x", "y", "width", "height"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise WorkspaceConfigurationError(f"{name} must be a finite normalized number")
            value = float(value)
            if not math.isfinite(value):
                raise WorkspaceConfigurationError(f"{name} must be finite")
            object.__setattr__(self, name, value)
        if not (0.0 <= self.x < 1.0 and 0.0 <= self.y < 1.0):
            raise WorkspaceConfigurationError("privacy mask origin must be within [0, 1)")
        if not (0.0 < self.width <= 1.0 and 0.0 < self.height <= 1.0):
            raise WorkspaceConfigurationError("privacy mask size must be within (0, 1]")
        if self.x + self.width > 1.0 or self.y + self.height > 1.0:
            raise WorkspaceConfigurationError("privacy mask must remain inside its assigned area")
        color = self.fill_color
        if not isinstance(color, (tuple, list)) or len(color) != 3:
            raise WorkspaceConfigurationError("fill_color must contain three RGB channels")
        normalized = []
        for channel in color:
            if isinstance(channel, bool) or not isinstance(channel, int) or not 0 <= channel <= 255:
                raise WorkspaceConfigurationError("RGB channels must be integers in [0, 255]")
            normalized.append(channel)
        object.__setattr__(self, "fill_color", tuple(normalized))


@dataclass(frozen=True, slots=True)
class WorkspaceArea:
    area_id: str
    rect: WorkspaceRect
    privacy_masks: tuple[WorkspacePrivacyMask, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "area_id", _identifier(self.area_id, "area_id"))
        if not isinstance(self.rect, WorkspaceRect):
            raise WorkspaceConfigurationError("rect must be a WorkspaceRect")
        if not isinstance(self.privacy_masks, (tuple, list)) or len(self.privacy_masks) > 16:
            raise WorkspaceConfigurationError("privacy_masks must contain at most 16 masks")
        masks = tuple(self.privacy_masks)
        if any(not isinstance(item, WorkspacePrivacyMask) for item in masks):
            raise WorkspaceConfigurationError("privacy_masks must contain WorkspacePrivacyMask objects")
        mask_ids = [item.mask_id for item in masks]
        if len(mask_ids) != len(set(mask_ids)):
            raise WorkspaceConfigurationError("privacy mask IDs must be unique within an area")
        object.__setattr__(self, "privacy_masks", masks)


@dataclass(frozen=True, slots=True)
class WorkspaceConfig:
    workspace_id: str
    areas: tuple[WorkspaceArea, ...]
    enabled: bool = False
    max_capture_bytes: int = 16 * 1024 * 1024
    max_pixels: int = 16_000_000
    max_dimension: int = 2048
    max_output_bytes: int = 5 * 1024 * 1024
    jpeg_quality: int = 86
    minimum_capture_interval_seconds: float = 0.5

    def __post_init__(self) -> None:
        object.__setattr__(self, "workspace_id", _identifier(self.workspace_id, "workspace_id"))
        if not isinstance(self.enabled, bool):
            raise WorkspaceConfigurationError("enabled must be boolean")
        if not isinstance(self.areas, (tuple, list)) or not self.areas:
            raise WorkspaceConfigurationError("at least one explicitly assigned area is required")
        areas = tuple(self.areas)
        if len(areas) > 16 or any(not isinstance(item, WorkspaceArea) for item in areas):
            raise WorkspaceConfigurationError("areas must contain 1-16 WorkspaceArea objects")
        ids = [item.area_id for item in areas]
        if len(ids) != len(set(ids)):
            raise WorkspaceConfigurationError("area_id values must be unique")
        object.__setattr__(self, "areas", areas)
        for name, value, low, high in (
            ("max_capture_bytes", self.max_capture_bytes, 1024, 32 * 1024 * 1024),
            ("max_pixels", self.max_pixels, 1024, 40_000_000),
            ("max_dimension", self.max_dimension, 128, 8192),
            ("max_output_bytes", self.max_output_bytes, 1024, 16 * 1024 * 1024),
            ("jpeg_quality", self.jpeg_quality, 50, 95),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise WorkspaceConfigurationError(f"{name} must be in [{low}, {high}]")
        if any(area.rect.width * area.rect.height > self.max_pixels for area in areas):
            raise WorkspaceConfigurationError("an assigned area exceeds max_pixels")
        interval = self.minimum_capture_interval_seconds
        if isinstance(interval, bool) or not isinstance(interval, (int, float)) or not math.isfinite(float(interval)) or not 0.0 <= interval <= 60.0:
            raise WorkspaceConfigurationError("minimum_capture_interval_seconds must be finite and in [0, 60]")
        object.__setattr__(self, "minimum_capture_interval_seconds", float(interval))

    def area(self, area_id: str) -> WorkspaceArea:
        for area in self.areas:
            if area.area_id == area_id:
                return area
        raise WorkspacePermissionError("requested area is not assigned to this workspace")


@dataclass(frozen=True, slots=True)
class WorkspaceFrame:
    frame_id: str
    workspace_id: str
    area_id: str
    captured_at: datetime
    image_bytes: bytes
    mime_type: str
    width: int
    height: int
    capture_duration_ms: float = 0.0
    privacy_masks_applied: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "frame_id", _identifier(self.frame_id, "frame_id"))
        object.__setattr__(self, "workspace_id", _identifier(self.workspace_id, "workspace_id"))
        object.__setattr__(self, "area_id", _identifier(self.area_id, "area_id"))
        object.__setattr__(self, "captured_at", _utc(self.captured_at, "captured_at"))
        if not isinstance(self.image_bytes, bytes) or not self.image_bytes:
            raise WorkspaceBackendError("image_bytes must be non-empty bytes")
        if self.mime_type != "image/jpeg":
            raise WorkspaceBackendError("workspace frames must be normalized to JPEG")
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 8192:
                raise WorkspaceBackendError(f"{name} is outside its permitted range")
        duration = self.capture_duration_ms
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(float(duration)) or not 0.0 <= duration <= 120_000.0:
            raise WorkspaceBackendError("capture_duration_ms must be finite and in [0, 120000]")
        object.__setattr__(self, "capture_duration_ms", float(duration))
        masks = tuple(self.privacy_masks_applied)
        if any(not isinstance(item, str) or not item for item in masks) or len(masks) != len(set(masks)):
            raise WorkspaceBackendError("privacy_masks_applied must contain unique non-empty IDs")
        object.__setattr__(self, "privacy_masks_applied", masks)

    @property
    def content_sha256(self) -> str:
        """Digest of the normalized image bytes; does not expose image content."""
        return hashlib.sha256(self.image_bytes).hexdigest()

    def metadata(self) -> dict[str, object]:
        return {
            "frame_id": self.frame_id, "workspace_id": self.workspace_id,
            "area_id": self.area_id, "captured_at": self.captured_at.isoformat(),
            "mime_type": self.mime_type, "width": self.width, "height": self.height,
            "image_size_bytes": len(self.image_bytes),
            "content_sha256": self.content_sha256,
            "capture_duration_ms": self.capture_duration_ms,
            "privacy_masks_applied": list(self.privacy_masks_applied),
        }


@runtime_checkable
class WorkspaceCaptureBackend(Protocol):
    def capture(self, rect: WorkspaceRect) -> bytes:
        """Return one encoded PNG/JPEG/WebP image for the exact requested rect."""
        ...


class GrimCaptureBackend:
    """Wayland capture backend using grim; never invokes a shell."""
    def __init__(self, *, executable: str = "grim", timeout_seconds: float = 10.0) -> None:
        if not isinstance(executable, str) or Path(executable).name != executable:
            raise WorkspaceConfigurationError("grim executable must be a command name")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(float(timeout_seconds)) or not 1 <= timeout_seconds <= 30:
            raise WorkspaceConfigurationError("timeout_seconds must be in [1, 30]")
        self.executable = executable
        self.timeout_seconds = float(timeout_seconds)

    def capture(self, rect: WorkspaceRect) -> bytes:
        if not isinstance(rect, WorkspaceRect):
            raise TypeError("rect must be a WorkspaceRect")
        if sys.platform != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
            raise WorkspaceBackendError("grim backend requires a Linux Wayland session")
        executable = shutil.which(self.executable)
        if executable is None:
            raise WorkspaceDependencyError("grim is not installed or is not on PATH")
        geometry = f"{rect.x},{rect.y} {rect.width}x{rect.height}"
        process = None
        selector = selectors.DefaultSelector()
        chunks: list[bytes] = []
        total = 0
        deadline = time.monotonic() + self.timeout_seconds
        try:
            process = subprocess.Popen(
                [executable, "-g", geometry, "-"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            assert process.stdout is not None
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise subprocess.TimeoutExpired(executable, self.timeout_seconds)
                chunk = os.read(process.stdout.fileno(), min(64 * 1024, 32 * 1024 * 1024 + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > 32 * 1024 * 1024:
                    raise WorkspaceBackendError("grim screenshot exceeds the 32 MiB backend limit")
                chunks.append(chunk)
            return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
        except (OSError, subprocess.TimeoutExpired) as exc:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            raise WorkspaceBackendError("grim capture failed or timed out") from exc
        except WorkspaceBackendError:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            raise
        finally:
            selector.close()
            if process is not None and process.stdout is not None:
                process.stdout.close()
        data = b"".join(chunks)
        if return_code != 0 or not data:
            raise WorkspaceBackendError("grim did not return a screenshot")
        return data


class MSSCaptureBackend:
    """Cross-platform capture backend; install the optional 'desktop' extra."""
    def capture(self, rect: WorkspaceRect) -> bytes:
        if not isinstance(rect, WorkspaceRect):
            raise TypeError("rect must be a WorkspaceRect")
        try:
            import mss
            import mss.tools
        except ImportError as exc:
            raise WorkspaceDependencyError("install HEA with the 'desktop' extra to use MSS capture") from exc
        monitor = {"left": rect.x, "top": rect.y, "width": rect.width, "height": rect.height}
        try:
            with mss.mss() as screen:
                shot = screen.grab(monitor)
                return mss.tools.to_png(shot.rgb, shot.size)
        except Exception as exc:
            raise WorkspaceBackendError("MSS could not capture the assigned workspace area") from exc


class LorkspaceModule:
    """Explicit caller-driven workspace capture module."""
    module_id = "desktop.lm"
    module_version = "1.1.0"

    def __init__(self, config: WorkspaceConfig, backend: WorkspaceCaptureBackend, *, clock=None, monotonic=None) -> None:
        if not isinstance(config, WorkspaceConfig):
            raise TypeError("config must be a WorkspaceConfig")
        if not isinstance(backend, WorkspaceCaptureBackend):
            raise TypeError("backend must implement capture(rect)")
        self.config = config
        self.backend = backend
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._monotonic = monotonic or time.monotonic
        self._last_capture: float | None = None
        self.running = False

    @property
    def areas(self) -> tuple[WorkspaceArea, ...]:
        return self.config.areas

    async def start(self, context) -> None:
        if self.running:
            raise WorkspaceError("LM is already running")
        self.running = True
        context.logger.info("Lorkspace Module ready", extra={"module_id": self.module_id})

    async def stop(self) -> None:
        self.running = False
        self._last_capture = None

    def capture(self, area_id: str) -> WorkspaceFrame:
        if not self.running:
            raise WorkspacePermissionError("LM must be running before capture")
        if not self.config.enabled:
            raise WorkspacePermissionError("workspace capture is disabled in configuration")
        area = self.config.area(area_id)
        now_mono = float(self._monotonic())
        if self._last_capture is not None and now_mono - self._last_capture < self.config.minimum_capture_interval_seconds:
            raise WorkspacePermissionError("capture rate limit has not elapsed")
        captured_at = _utc(self._clock(), "capture clock")
        try:
            raw = self.backend.capture(area.rect)
        except WorkspaceError:
            raise
        except Exception as exc:
            raise WorkspaceBackendError("workspace backend failed") from exc
        if not isinstance(raw, bytes) or not raw or len(raw) > self.config.max_capture_bytes:
            raise WorkspaceBackendError("capture is empty or exceeds max_capture_bytes")
        image_bytes, width, height, applied_masks = self._normalize(raw, area=area)
        finished_mono = float(self._monotonic())
        if not math.isfinite(finished_mono):
            raise WorkspaceBackendError("capture monotonic clock returned a non-finite value")
        duration_ms = max(0.0, finished_mono - now_mono) * 1000.0
        self._last_capture = finished_mono
        return WorkspaceFrame(
            frame_id=f"frame:{uuid4()}", workspace_id=self.config.workspace_id,
            area_id=area.area_id, captured_at=captured_at, image_bytes=image_bytes,
            mime_type="image/jpeg", width=width, height=height,
            capture_duration_ms=duration_ms, privacy_masks_applied=applied_masks,
        )

    def _normalize(
        self, raw: bytes, *, area: WorkspaceArea | None = None
    ) -> tuple[bytes, int, int, tuple[str, ...]]:
        try:
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise WorkspaceDependencyError("install HEA with the 'desktop' extra for image normalization") from exc
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw)) as probe:
                    fmt = (probe.format or "").upper()
                    if fmt not in {"PNG", "JPEG", "WEBP"} or getattr(probe, "n_frames", 1) != 1:
                        raise WorkspaceBackendError("unsupported or animated screenshot format")
                    probe.verify()
                with Image.open(BytesIO(raw)) as source:
                    width, height = source.size
                    if width < 1 or height < 1 or width * height > self.config.max_pixels:
                        raise WorkspaceBackendError("screenshot dimensions exceed configured pixel limit")
                    source.load()
                    image = ImageOps.exif_transpose(source).convert("RGB")
                    image.thumbnail((self.config.max_dimension, self.config.max_dimension), Image.Resampling.LANCZOS)
                    clean = Image.new("RGB", image.size)
                    clean.paste(image)
                    applied_masks: list[str] = []
                    if area is not None and area.privacy_masks:
                        from PIL import ImageDraw
                        draw = ImageDraw.Draw(clean)
                        for mask in area.privacy_masks:
                            left = max(0, min(clean.width - 1, int(math.floor(mask.x * clean.width))))
                            top = max(0, min(clean.height - 1, int(math.floor(mask.y * clean.height))))
                            right = max(left + 1, min(clean.width, int(math.ceil((mask.x + mask.width) * clean.width))))
                            bottom = max(top + 1, min(clean.height, int(math.ceil((mask.y + mask.height) * clean.height))))
                            draw.rectangle((left, top, right - 1, bottom - 1), fill=mask.fill_color)
                            applied_masks.append(mask.mask_id)
                    output = BytesIO()
                    clean.save(output, format="JPEG", quality=self.config.jpeg_quality, optimize=True)
                    data = output.getvalue()
                    if not data or len(data) > self.config.max_output_bytes:
                        raise WorkspaceBackendError("normalized screenshot exceeds max_output_bytes")
                    return data, clean.width, clean.height, tuple(applied_masks)
        except WorkspaceError:
            raise
        except Exception as exc:
            raise WorkspaceBackendError("screenshot could not be decoded safely") from exc
