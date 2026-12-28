"""Renderer-agnostic visual expression and avatar-state mapping.

EFES values are computational state inputs, not labels for real emotions.
The mapper produces bounded numeric channels only; it makes no claims about
subjective states. No renderer, model download or 3D engine is started here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Mapping, Protocol, runtime_checkable

from hea.efes import AffectSnapshot


_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class AvatarError(RuntimeError):
    """Base class for avatar/renderer failures."""


class AvatarConfigurationError(AvatarError, ValueError):
    """Invalid avatar backend or mapping configuration."""


class AvatarInputError(AvatarError, ValueError):
    """Invalid expression, viseme, asset or frame input."""


class AvatarBackendError(AvatarError):
    """Avatar backend could not write or apply a state frame."""


def _finite(value: object, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AvatarInputError(f"{name} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise AvatarInputError(f"{name} must be finite and in [{low}, {high}]")
    return number


def _pairs(values: Mapping[str, object], *, kind: str) -> tuple[tuple[str, float], ...]:
    if not isinstance(values, Mapping) or len(values) > 64:
        raise AvatarInputError(f"{kind} must be a mapping of at most 64 values")
    pairs: list[tuple[str, float]] = []
    for name, raw in values.items():
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
            raise AvatarInputError(f"invalid {kind} channel name")
        if kind == "blend_shapes":
            value = _finite(raw, name, 0.0, 1.0)
        else:
            value = _finite(raw, name, -180.0, 180.0)
        pairs.append((name, value))
    return tuple(sorted(pairs))


@dataclass(frozen=True, slots=True)
class ExpressionFrame:
    sequence: int
    created_at: str
    blend_shapes: tuple[tuple[str, float], ...]
    pose: tuple[tuple[str, float], ...]
    source_vector: tuple[float, float, float]
    algorithm_version: str = "hea-gs-v1"

    def __post_init__(self) -> None:
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise AvatarInputError("sequence must be a positive integer")
        try:
            parsed = datetime.fromisoformat(self.created_at)
        except (TypeError, ValueError) as exc:
            raise AvatarInputError("created_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise AvatarInputError("created_at must include a timezone")
        if not isinstance(self.blend_shapes, tuple) or tuple(sorted(self.blend_shapes)) != self.blend_shapes:
            raise AvatarInputError("blend_shapes must be a sorted tuple")
        if not isinstance(self.pose, tuple) or tuple(sorted(self.pose)) != self.pose:
            raise AvatarInputError("pose must be a sorted tuple")
        _pairs(dict(self.blend_shapes), kind="blend_shapes")
        _pairs(dict(self.pose), kind="pose")
        if not isinstance(self.source_vector, tuple) or len(self.source_vector) != 3:
            raise AvatarInputError("source_vector must contain valence, arousal and dominance")
        _finite(self.source_vector[0], "valence", -1.0, 1.0)
        _finite(self.source_vector[1], "arousal", 0.0, 1.0)
        _finite(self.source_vector[2], "dominance", -1.0, 1.0)
        if self.algorithm_version != "hea-gs-v1":
            raise AvatarInputError("unsupported expression algorithm version")

    def to_dict(self) -> dict[str, object]:
        return {
            "sequence": self.sequence,
            "created_at": self.created_at,
            "blend_shapes": dict(self.blend_shapes),
            "pose": dict(self.pose),
            "source_vector": {
                "valence": self.source_vector[0],
                "arousal": self.source_vector[1],
                "dominance": self.source_vector[2],
            },
            "algorithm_version": self.algorithm_version,
        }


class ExpressionMapper:
    """Map the EFES vector to neutral, bounded visual parameters."""

    def __init__(self) -> None:
        self._sequence = 0

    @staticmethod
    def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
        return min(high, max(low, value))

    def map(self, snapshot: AffectSnapshot) -> ExpressionFrame:
        if not isinstance(snapshot, AffectSnapshot):
            raise TypeError("snapshot must be AffectSnapshot")
        v = snapshot.vector.valence
        a = snapshot.vector.arousal
        d = snapshot.vector.dominance
        positive = max(v, 0.0)
        negative = max(-v, 0.0)
        control = max(d, 0.0)
        low_control = max(-d, 0.0)
        shapes = {
            "brow_raise": self._clamp(0.10 + 0.50 * a + 0.10 * low_control),
            "brow_lower": self._clamp(0.35 * negative + 0.35 * low_control),
            "eye_wide": self._clamp(0.10 + 0.55 * a),
            "frown": self._clamp(0.60 * negative),
            "smile": self._clamp(0.70 * positive * (0.75 + 0.25 * control)),
        }
        # Head pose is expressed as degrees, not as a blendshape weight.
        pose = {"head_tilt_degrees": 8.0 * d}
        self._sequence += 1
        return ExpressionFrame(
            sequence=self._sequence,
            created_at=datetime.now(timezone.utc).isoformat(),
            blend_shapes=tuple(sorted(shapes.items())),
            pose=tuple(sorted(pose.items())),
            source_vector=(v, a, d),
        )


@dataclass(frozen=True, slots=True)
class ExpressionSmootherConfig:
    time_constant_seconds: float = 0.22
    max_rate_per_second: float = 3.0

    def __post_init__(self) -> None:
        _finite(self.time_constant_seconds, "time_constant_seconds", 0.01, 10.0)
        _finite(self.max_rate_per_second, "max_rate_per_second", 0.01, 20.0)


class ExpressionSmoother:
    """Bounded exponential smoothing with a per-second change limiter."""

    def __init__(self, config: ExpressionSmootherConfig | None = None) -> None:
        self.config = config or ExpressionSmootherConfig()
        if not isinstance(self.config, ExpressionSmootherConfig):
            raise TypeError("config must be ExpressionSmootherConfig")
        self._previous: ExpressionFrame | None = None

    def reset(self) -> None:
        self._previous = None

    def smooth(self, target: ExpressionFrame, *, elapsed_seconds: float) -> ExpressionFrame:
        if not isinstance(target, ExpressionFrame):
            raise TypeError("target must be ExpressionFrame")
        dt = _finite(elapsed_seconds, "elapsed_seconds", 0.0, 5.0)
        previous = self._previous
        if previous is None:
            previous_shapes = {name: 0.0 for name, _ in target.blend_shapes}
            previous_pose = {name: 0.0 for name, _ in target.pose}
        else:
            previous_shapes = dict(previous.blend_shapes)
            previous_pose = dict(previous.pose)
        alpha = 1.0 - math.exp(-dt / self.config.time_constant_seconds) if dt > 0 else 0.0
        max_delta = self.config.max_rate_per_second * dt

        def advance(old: float, new: float, low: float, high: float) -> float:
            interpolated = old + alpha * (new - old)
            interpolated = min(old + max_delta, max(old - max_delta, interpolated))
            return min(high, max(low, interpolated))

        shapes = {
            name: advance(previous_shapes.get(name, 0.0), value, 0.0, 1.0)
            for name, value in target.blend_shapes
        }
        pose = {
            name: advance(previous_pose.get(name, 0.0), value, -180.0, 180.0)
            for name, value in target.pose
        }
        result = ExpressionFrame(
            sequence=target.sequence,
            created_at=datetime.now(timezone.utc).isoformat(),
            blend_shapes=tuple(sorted(shapes.items())),
            pose=tuple(sorted(pose.items())),
            source_vector=target.source_vector,
        )
        self._previous = result
        return result


class Viseme(str, Enum):
    REST = "REST"
    A = "A"
    E = "E"
    I = "I"
    O = "O"
    U = "U"
    MBP = "MBP"
    FV = "FV"
    L = "L"
    WQ = "WQ"
    ETC = "ETC"


@dataclass(frozen=True, slots=True)
class VisemeCue:
    start_ms: int
    end_ms: int
    viseme: Viseme

    def __post_init__(self) -> None:
        for name in ("start_ms", "end_ms"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise AvatarInputError(f"{name} must be a non-negative integer")
        if self.end_ms <= self.start_ms or self.end_ms > 300_000:
            raise AvatarInputError("viseme cue must have a positive duration and end by 300000 ms")
        if not isinstance(self.viseme, Viseme):
            raise AvatarInputError("viseme must be a Viseme enum value")


class VisemeTimeline:
    def __init__(self, cues: tuple[VisemeCue, ...] = ()) -> None:
        if not isinstance(cues, tuple) or len(cues) > 4096 or any(not isinstance(cue, VisemeCue) for cue in cues):
            raise AvatarInputError("cues must be a tuple of at most 4096 VisemeCue values")
        previous_end = 0
        for cue in cues:
            if cue.start_ms < previous_end:
                raise AvatarInputError("viseme cues must be ordered and non-overlapping")
            previous_end = cue.end_ms
        self.cues = cues

    def at(self, timestamp_ms: int) -> Viseme:
        if isinstance(timestamp_ms, bool) or not isinstance(timestamp_ms, int) or not 0 <= timestamp_ms <= 300_000:
            raise AvatarInputError("timestamp_ms must be an integer between 0 and 300000")
        for cue in self.cues:
            if cue.start_ms <= timestamp_ms < cue.end_ms:
                return cue.viseme
            if cue.start_ms > timestamp_ms:
                break
        return Viseme.REST


_VISEME_SHAPES: dict[Viseme, dict[str, float]] = {
    Viseme.REST: {"mouth_open": 0.0, "mouth_wide": 0.0, "mouth_round": 0.0, "mouth_press": 0.0},
    Viseme.A: {"mouth_open": 1.0, "mouth_wide": 0.45, "mouth_round": 0.0, "mouth_press": 0.0},
    Viseme.E: {"mouth_open": 0.45, "mouth_wide": 0.85, "mouth_round": 0.0, "mouth_press": 0.0},
    Viseme.I: {"mouth_open": 0.22, "mouth_wide": 1.0, "mouth_round": 0.0, "mouth_press": 0.0},
    Viseme.O: {"mouth_open": 0.60, "mouth_wide": 0.0, "mouth_round": 1.0, "mouth_press": 0.0},
    Viseme.U: {"mouth_open": 0.25, "mouth_wide": 0.0, "mouth_round": 0.95, "mouth_press": 0.0},
    Viseme.MBP: {"mouth_open": 0.0, "mouth_wide": 0.0, "mouth_round": 0.0, "mouth_press": 1.0},
    Viseme.FV: {"mouth_open": 0.18, "mouth_wide": 0.2, "mouth_round": 0.0, "mouth_press": 0.1},
    Viseme.L: {"mouth_open": 0.25, "mouth_wide": 0.3, "mouth_round": 0.0, "mouth_press": 0.0},
    Viseme.WQ: {"mouth_open": 0.2, "mouth_wide": 0.0, "mouth_round": 0.8, "mouth_press": 0.0},
    Viseme.ETC: {"mouth_open": 0.35, "mouth_wide": 0.25, "mouth_round": 0.15, "mouth_press": 0.0},
}


def viseme_blend_shapes(viseme: Viseme) -> dict[str, float]:
    if not isinstance(viseme, Viseme):
        raise AvatarInputError("viseme must be a Viseme enum value")
    return dict(_VISEME_SHAPES[viseme])


@dataclass(frozen=True, slots=True)
class AvatarFrame:
    schema_version: int
    sequence: int
    created_at: str
    blend_shapes: tuple[tuple[str, float], ...]
    pose: tuple[tuple[str, float], ...]
    viseme: Viseme

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise AvatarInputError("unsupported avatar state schema")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise AvatarInputError("sequence must be positive")
        if not isinstance(self.viseme, Viseme):
            raise AvatarInputError("viseme must be a Viseme")
        try:
            parsed = datetime.fromisoformat(self.created_at)
        except (TypeError, ValueError) as exc:
            raise AvatarInputError("created_at must be ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise AvatarInputError("created_at must include a timezone")
        if tuple(sorted(self.blend_shapes)) != self.blend_shapes or tuple(sorted(self.pose)) != self.pose:
            raise AvatarInputError("blend-shape and pose tuples must be sorted")
        _pairs(dict(self.blend_shapes), kind="blend_shapes")
        _pairs(dict(self.pose), kind="pose")

    def to_payload(self) -> dict[str, object]:
        combined = dict(self.blend_shapes)
        combined.update(viseme_blend_shapes(self.viseme))
        return {
            "schema_version": self.schema_version,
            "sequence": self.sequence,
            "created_at": self.created_at,
            "blend_shapes": combined,
            "pose": dict(self.pose),
            "viseme": self.viseme.value,
        }


@dataclass(frozen=True, slots=True)
class AvatarRenderReceipt:
    path: Path
    sequence: int
    size_bytes: int
    sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.path, Path):
            raise AvatarInputError("receipt path must be pathlib.Path")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise AvatarInputError("receipt sequence must be positive")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes < 1:
            raise AvatarInputError("receipt size_bytes must be positive")
        if not isinstance(self.sha256, str) or len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise AvatarInputError("receipt sha256 must be lowercase hexadecimal")


@runtime_checkable
class AvatarBackend(Protocol):
    def apply(self, frame: AvatarFrame) -> AvatarRenderReceipt: ...


@dataclass(frozen=True, slots=True)
class JsonFileAvatarConfig:
    state_file: Path
    max_bytes: int = 65_536
    file_mode: int = 0o600

    def __post_init__(self) -> None:
        if not isinstance(self.state_file, Path):
            object.__setattr__(self, "state_file", Path(self.state_file))
        if self.state_file.suffix.lower() != ".json":
            raise AvatarConfigurationError("state_file must use a .json extension")
        if isinstance(self.max_bytes, bool) or not isinstance(self.max_bytes, int) or not 1024 <= self.max_bytes <= 1_048_576:
            raise AvatarConfigurationError("max_bytes must be between 1024 and 1048576")
        if isinstance(self.file_mode, bool) or not isinstance(self.file_mode, int) or self.file_mode & ~0o777:
            raise AvatarConfigurationError("file_mode must contain valid permission bits")


class JsonFileAvatarBackend:
    """Atomically write a bounded numeric snapshot for an external renderer."""

    def __init__(self, config: JsonFileAvatarConfig) -> None:
        if not isinstance(config, JsonFileAvatarConfig):
            raise TypeError("config must be JsonFileAvatarConfig")
        self.config = config

    def apply(self, frame: AvatarFrame) -> AvatarRenderReceipt:
        if not isinstance(frame, AvatarFrame):
            raise TypeError("frame must be AvatarFrame")
        destination = self.config.state_file.expanduser()
        try:
            parent = destination.parent.resolve(strict=True)
            if not parent.is_dir():
                raise AvatarBackendError("avatar state parent must be an existing directory")
            destination = parent / destination.name
            if destination.is_symlink():
                raise AvatarBackendError("avatar state file must not be a symlink")
            if destination.exists() and not destination.is_file():
                raise AvatarBackendError("avatar state target must be a regular file")
        except AvatarBackendError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise AvatarBackendError("could not resolve avatar state file") from exc

        payload = json.dumps(frame.to_payload(), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(payload) > self.config.max_bytes:
            raise AvatarBackendError("avatar JSON state exceeds max_bytes")

        fd = -1
        temp_path: Path | None = None
        try:
            fd, name = tempfile.mkstemp(prefix=".hea-avatar-", suffix=".tmp", dir=parent)
            temp_path = Path(name)
            os.fchmod(fd, self.config.file_mode)
            with os.fdopen(fd, "wb", closefd=True) as stream:
                fd = -1
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, destination)
            temp_path = None
            dir_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError as exc:
            raise AvatarBackendError(f"could not write avatar state ({type(exc).__name__})") from exc
        finally:
            if fd >= 0:
                os.close(fd)
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass

        digest = hashlib.sha256(payload).hexdigest()
        return AvatarRenderReceipt(destination, frame.sequence, len(payload), digest)


class AvatarService:
    """Map EFES snapshots to renderer frames and serialize backend access."""

    def __init__(
        self,
        backend: AvatarBackend,
        *,
        mapper: ExpressionMapper | None = None,
        smoother: ExpressionSmoother | None = None,
    ) -> None:
        if not callable(getattr(backend, "apply", None)):
            raise TypeError("backend must implement apply(frame)")
        self.backend = backend
        self.mapper = mapper or ExpressionMapper()
        self.smoother = smoother or ExpressionSmoother()
        self._lock = asyncio.Lock()
        self._sequence = 0

    async def apply(
        self,
        snapshot: AffectSnapshot,
        *,
        elapsed_seconds: float = 0.1,
        viseme: Viseme = Viseme.REST,
    ) -> tuple[AvatarFrame, AvatarRenderReceipt]:
        if not isinstance(snapshot, AffectSnapshot):
            raise TypeError("snapshot must be AffectSnapshot")
        if not isinstance(viseme, Viseme):
            raise AvatarInputError("viseme must be Viseme")
        async with self._lock:
            expression = self.mapper.map(snapshot)
            expression = self.smoother.smooth(expression, elapsed_seconds=elapsed_seconds)
            self._sequence += 1
            frame = AvatarFrame(
                schema_version=1,
                sequence=self._sequence,
                created_at=datetime.now(timezone.utc).isoformat(),
                blend_shapes=expression.blend_shapes,
                pose=expression.pose,
                viseme=viseme,
            )
            receipt = await asyncio.to_thread(self.backend.apply, frame)
            if not isinstance(receipt, AvatarRenderReceipt) or receipt.sequence != frame.sequence:
                raise AvatarBackendError("avatar backend returned an invalid receipt")
            return frame, receipt


@dataclass(frozen=True, slots=True)
class AvatarAssetManifest:
    asset_id: str
    path: Path
    format: str
    author: str
    license_id: str
    source_url: str | None = None
    sha256: str | None = None
    license_reviewed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.asset_id, str) or not _ID_RE.fullmatch(self.asset_id):
            raise AvatarInputError("asset_id must be a safe identifier")
        if not isinstance(self.path, Path):
            object.__setattr__(self, "path", Path(self.path))
        if self.format not in {"glb", "gltf", "vrm"}:
            raise AvatarInputError("format must be glb, gltf or vrm")
        if self.path.suffix.lower().lstrip(".") != self.format:
            raise AvatarInputError("asset path extension must match format")
        if not isinstance(self.author, str) or not self.author.strip() or len(self.author) > 256:
            raise AvatarInputError("author must be provided")
        if not isinstance(self.license_id, str) or not self.license_id.strip() or len(self.license_id) > 128 or self.license_id.casefold() in {"unknown", "unspecified", "none"}:
            raise AvatarInputError("a specific asset license_id is required")
        if self.source_url is not None and (not isinstance(self.source_url, str) or len(self.source_url) > 2048 or not self.source_url.startswith(("https://", "http://"))):
            raise AvatarInputError("source_url must be an HTTP(S) URL")
        if self.sha256 is not None and (not isinstance(self.sha256, str) or len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256)):
            raise AvatarInputError("sha256 must be lowercase hexadecimal")
        if not isinstance(self.license_reviewed, bool):
            raise AvatarInputError("license_reviewed must be boolean")


class AvatarAssetCatalog:
    """In-memory catalog; only assets with reviewed, specific licenses are usable."""

    def __init__(self) -> None:
        self._assets: dict[str, AvatarAssetManifest] = {}

    def register(self, manifest: AvatarAssetManifest) -> None:
        if not isinstance(manifest, AvatarAssetManifest):
            raise TypeError("manifest must be AvatarAssetManifest")
        if not manifest.license_reviewed:
            raise AvatarInputError("asset license must be reviewed before registration")
        try:
            path = manifest.path.expanduser().resolve(strict=True)
            if not path.is_file():
                raise AvatarInputError("avatar asset path must be a regular file")
            if manifest.sha256 is not None:
                hasher = hashlib.sha256()
                with path.open("rb") as asset_stream:
                    for chunk in iter(lambda: asset_stream.read(1024 * 1024), b""):
                        hasher.update(chunk)
                if hasher.hexdigest() != manifest.sha256:
                    raise AvatarInputError("avatar asset SHA-256 does not match manifest")
        except AvatarInputError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise AvatarInputError("avatar asset path is not accessible") from exc
        if manifest.asset_id in self._assets:
            raise AvatarInputError("avatar asset_id is already registered")
        self._assets[manifest.asset_id] = manifest

    def get(self, asset_id: str) -> AvatarAssetManifest | None:
        return self._assets.get(asset_id)

    def list_assets(self) -> tuple[AvatarAssetManifest, ...]:
        return tuple(self._assets[key] for key in sorted(self._assets))
