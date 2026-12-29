"""Lursor MiniModule (LRMM): one-workspace, allowlisted cursor access.

LRMM can observe the pointer and, only when separately enabled, move it
inside an LM-assigned area. It never clicks, types, scrolls or launches apps.
Cursor PNGs are resolved from the bundled Bibata theme without modifying the
operating-system-wide cursor theme.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from uuid import uuid4

from .lm import LorkspaceModule, WorkspaceFrame, _identifier, _utc


class CursorError(RuntimeError):
    """Base error for LRMM."""


class CursorPermissionError(CursorError):
    """Pointer observation or movement is disabled."""


class CursorOutsideAssignedAreaError(CursorError):
    """The pointer is outside all areas assigned to LM."""


class CursorBackendError(CursorError):
    """The platform cursor backend failed."""


class CursorThemeError(CursorError):
    """A cursor asset is unavailable or invalid."""


@dataclass(frozen=True, slots=True)
class CursorConfig:
    enabled: bool = False
    allow_movement: bool = False
    max_moves_per_second: int = 8
    theme_name: str = "Bibata-Modern-Ice"

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool) or not isinstance(self.allow_movement, bool):
            raise CursorError("enabled and allow_movement must be booleans")
        if isinstance(self.max_moves_per_second, bool) or not isinstance(self.max_moves_per_second, int) or not 1 <= self.max_moves_per_second <= 30:
            raise CursorError("max_moves_per_second must be an integer in [1, 30]")
        if self.theme_name != "Bibata-Modern-Ice":
            raise CursorThemeError("only the bundled Bibata-Modern-Ice theme is currently supported")


@dataclass(frozen=True, slots=True)
class CursorSnapshot:
    workspace_id: str
    area_id: str
    x: int
    y: int
    observed_at: datetime
    icon_name: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "workspace_id", _identifier(self.workspace_id, "workspace_id"))
        object.__setattr__(self, "area_id", _identifier(self.area_id, "area_id"))
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        for name in ("x", "y"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not -32768 <= value <= 32768:
                raise CursorError(f"{name} must be an integer desktop coordinate")
        if not isinstance(self.icon_name, str) or self.icon_name not in CursorTheme.ALLOWED_ICONS:
            raise CursorThemeError("unsupported cursor icon")


class CursorBackend:
    """Structural base class for cursor position and movement adapters."""
    def get_position(self) -> tuple[int, int]:
        raise NotImplementedError
    def move_to(self, x: int, y: int) -> None:
        raise NotImplementedError


class CursorTheme:
    ALLOWED_ICONS = frozenset({
        "left_ptr", "hand1", "grabbing", "crosshair", "move", "copy",
        "crossed_circle", "pencil", "question_arrow", "pointer-move",
        "context-menu", "link", "plus",
    })

    def __init__(self, assets_root: str | Path | None = None) -> None:
        if assets_root is None:
            repository_assets = Path(__file__).resolve().parents[3] / "assets" / "lrmm"
            working_directory_assets = Path.cwd() / "assets" / "lrmm"
            assets_root = (
                repository_assets
                if repository_assets.is_dir()
                else working_directory_assets
            )
        self.assets_root = Path(assets_root).expanduser().resolve()

    def resolve(self, icon_name: str) -> Path:
        if not isinstance(icon_name, str) or icon_name not in self.ALLOWED_ICONS:
            raise CursorThemeError("cursor icon is not in the allowlist")
        theme_source = self.assets_root / "Bibata-Modern-Ice"
        candidate_source = theme_source / f"{icon_name}.png"
        if theme_source.is_symlink() or candidate_source.is_symlink():
            raise CursorThemeError("cursor theme assets must not be symbolic links")
        theme = theme_source.resolve()
        candidate = candidate_source.resolve()
        if theme not in candidate.parents or not candidate.is_file():
            raise CursorThemeError(f"cursor asset is unavailable: {icon_name}")
        try:
            if candidate.stat().st_size > 2 * 1024 * 1024:
                raise CursorThemeError("cursor asset exceeds 2 MiB")
            with candidate.open("rb") as stream:
                if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise CursorThemeError("cursor asset is not a PNG")
        except OSError as exc:
            raise CursorThemeError("cursor asset cannot be read") from exc
        return candidate

    def load_image(self, icon_name: str):
        """Load one bounded allowlisted icon as an RGBA Pillow image."""
        path = self.resolve(icon_name)
        try:
            from PIL import Image
        except ImportError as exc:
            raise CursorThemeError("Pillow is required to render cursor overlays") from exc
        try:
            with Image.open(path) as source:
                if source.format != "PNG" or source.width > 512 or source.height > 512:
                    raise CursorThemeError("cursor icon dimensions or format are unsupported")
                source.load()
                return source.convert("RGBA").copy()
        except CursorThemeError:
            raise
        except Exception as exc:
            raise CursorThemeError("cursor asset could not be decoded") from exc


class HyprlandCursorBackend(CursorBackend):
    """Hyprland Wayland adapter using fixed hyprctl argv, never a shell."""
    def __init__(self, *, executable: str = "hyprctl", timeout_seconds: float = 2.0) -> None:
        if not isinstance(executable, str) or Path(executable).name != executable:
            raise CursorBackendError("hyprctl executable must be a command name")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(float(timeout_seconds)) or not 0.2 <= timeout_seconds <= 10:
            raise CursorBackendError("timeout_seconds must be in [0.2, 10]")
        self.executable = executable
        self.timeout_seconds = float(timeout_seconds)

    def _run(self, *args: str) -> str:
        executable = shutil.which(self.executable)
        if executable is None:
            raise CursorBackendError("hyprctl is not installed or is not on PATH")
        try:
            result = subprocess.run(
                [executable, *args], capture_output=True, text=True,
                check=False, timeout=self.timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CursorBackendError("Hyprland cursor request failed or timed out") from exc
        if result.returncode != 0:
            raise CursorBackendError("Hyprland rejected the cursor request")
        return result.stdout.strip()

    def get_position(self) -> tuple[int, int]:
        if sys_platform() != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
            raise CursorBackendError("Hyprland cursor backend requires Linux Wayland")
        raw = self._run("-j", "cursorpos")
        try:
            value = json.loads(raw)
            x, y = value["x"], value["y"]
            if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
                raise ValueError
            return x, y
        except (ValueError, KeyError, TypeError) as exc:
            raise CursorBackendError("Hyprland returned an invalid cursor position") from exc

    def move_to(self, x: int, y: int) -> None:
        if sys_platform() != "linux" or not os.environ.get("WAYLAND_DISPLAY"):
            raise CursorBackendError("Hyprland cursor backend requires Linux Wayland")
        self._run("dispatch", "movecursor", str(x), str(y))


def sys_platform() -> str:
    import sys
    return sys.platform


class Win32CursorBackend(CursorBackend):
    """Windows native pointer backend; no keyboard or click injection."""
    def __init__(self) -> None:
        if os.name != "nt":
            raise CursorBackendError("Win32 cursor backend is available only on Windows")
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)

    def get_position(self) -> tuple[int, int]:
        point = wintypes.POINT()
        if not self._user32.GetCursorPos(ctypes.byref(point)):
            raise CursorBackendError("GetCursorPos failed")
        return int(point.x), int(point.y)

    def move_to(self, x: int, y: int) -> None:
        if not self._user32.SetCursorPos(int(x), int(y)):
            raise CursorBackendError("SetCursorPos failed")


class LRMM:
    module_id = "desktop.lrmm"
    module_version = "1.0.0"

    def __init__(self, lm: LorkspaceModule, backend: CursorBackend, config: CursorConfig | None = None, *, theme: CursorTheme | None = None, clock=None, monotonic=None) -> None:
        if not isinstance(lm, LorkspaceModule):
            raise TypeError("LRMM requires a LorkspaceModule")
        if not callable(getattr(backend, "get_position", None)) or not callable(getattr(backend, "move_to", None)):
            raise TypeError("cursor backend must implement get_position() and move_to(x, y)")
        self.lm = lm
        self.backend = backend
        self.config = config or CursorConfig()
        if not isinstance(self.config, CursorConfig):
            raise TypeError("config must be a CursorConfig")
        self.theme = theme or CursorTheme()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._monotonic = monotonic or time.monotonic
        self._last_move: float | None = None
        self.running = False

    async def start(self, context) -> None:
        if self.running:
            raise CursorError("LRMM is already running")
        if not self.lm.running:
            raise CursorPermissionError("LM must be active before LRMM")
        self.running = True
        context.logger.info("Lursor MiniModule ready", extra={"module_id": self.module_id})

    async def stop(self) -> None:
        self.running = False
        self._last_move = None

    def observe(self, *, icon_name: str = "left_ptr") -> CursorSnapshot:
        self._require_active()
        if not self.config.enabled:
            raise CursorPermissionError("cursor observation is disabled in configuration")
        self.theme.resolve(icon_name)
        try:
            x, y = self.backend.get_position()
        except CursorError:
            raise
        except Exception as exc:
            raise CursorBackendError("cursor position could not be read") from exc
        area = next((item for item in self.lm.areas if item.rect.contains(x, y)), None)
        if area is None:
            raise CursorOutsideAssignedAreaError("cursor is outside all LM-assigned work areas")
        return CursorSnapshot(
            workspace_id=self.lm.config.workspace_id, area_id=area.area_id,
            x=x, y=y, observed_at=_utc(self._clock(), "cursor clock"),
            icon_name=icon_name,
        )

    def annotate_frame(self, frame: WorkspaceFrame, *, icon_name: str = "left_ptr") -> WorkspaceFrame:
        """Overlay the Bibata pointer in a frame only when it is inside that frame's area.

        This changes only the returned in-memory screenshot. It does not alter
        the operating-system cursor theme or generate pointer input.
        """
        self._require_active()
        if not self.config.enabled:
            raise CursorPermissionError("cursor observation is disabled in configuration")
        if not isinstance(frame, WorkspaceFrame):
            raise TypeError("frame must be a WorkspaceFrame")
        if frame.workspace_id != self.lm.config.workspace_id:
            raise CursorPermissionError("frame belongs to another LM workspace")
        area = self.lm.config.area(frame.area_id)
        try:
            pointer = self.observe(icon_name=icon_name)
        except CursorOutsideAssignedAreaError:
            return frame
        if pointer.area_id != frame.area_id:
            return frame
        try:
            from PIL import Image
        except ImportError as exc:
            raise CursorThemeError("Pillow is required to render cursor overlays") from exc
        try:
            with Image.open(BytesIO(frame.image_bytes)) as source:
                base = source.convert("RGBA")
            cursor = self.theme.load_image(icon_name)
            # Keep the pointer overlay legible and bounded in the output frame.
            if max(cursor.size) > 64:
                cursor.thumbnail((64, 64), Image.Resampling.LANCZOS)
            scale_x = frame.width / area.rect.width
            scale_y = frame.height / area.rect.height
            px = round((pointer.x - area.rect.x) * scale_x)
            py = round((pointer.y - area.rect.y) * scale_y)
            base.alpha_composite(cursor, (px, py))
            output = BytesIO()
            base.convert("RGB").save(
                output, format="JPEG", quality=self.lm.config.jpeg_quality, optimize=True
            )
            encoded = output.getvalue()
            if not encoded or len(encoded) > self.lm.config.max_output_bytes:
                raise CursorThemeError("cursor-annotated frame exceeds configured output size")
            return WorkspaceFrame(
                frame_id=f"frame:{uuid4()}",
                workspace_id=frame.workspace_id,
                area_id=frame.area_id,
                captured_at=frame.captured_at,
                image_bytes=encoded,
                mime_type="image/jpeg",
                width=frame.width,
                height=frame.height,
            )
        except CursorThemeError:
            raise
        except Exception as exc:
            raise CursorThemeError("cursor overlay could not be rendered") from exc

    def move_to(self, x: int, y: int, *, area_id: str, icon_name: str = "left_ptr") -> CursorSnapshot:
        self._require_active()
        if not self.config.enabled or not self.config.allow_movement:
            raise CursorPermissionError("cursor movement requires enabled=True and allow_movement=True")
        if isinstance(x, bool) or not isinstance(x, int) or isinstance(y, bool) or not isinstance(y, int):
            raise CursorError("cursor coordinates must be integers")
        area = self.lm.config.area(area_id)
        if not area.rect.contains(x, y):
            raise CursorOutsideAssignedAreaError("requested cursor position is outside the assigned area")
        self.theme.resolve(icon_name)
        now = float(self._monotonic())
        interval = 1.0 / self.config.max_moves_per_second
        if self._last_move is not None and now - self._last_move < interval:
            raise CursorPermissionError("cursor movement rate limit has not elapsed")
        try:
            self.backend.move_to(x, y)
            actual_x, actual_y = self.backend.get_position()
        except CursorError:
            raise
        except Exception as exc:
            raise CursorBackendError("cursor movement failed") from exc
        if not area.rect.contains(actual_x, actual_y):
            raise CursorOutsideAssignedAreaError("backend moved cursor outside the assigned area")
        self._last_move = now
        return CursorSnapshot(
            workspace_id=self.lm.config.workspace_id, area_id=area.area_id,
            x=actual_x, y=actual_y, observed_at=_utc(self._clock(), "cursor clock"),
            icon_name=icon_name,
        )

    def _require_active(self) -> None:
        if not self.running or not self.lm.running:
            raise CursorPermissionError("LM and LRMM must both be running")
