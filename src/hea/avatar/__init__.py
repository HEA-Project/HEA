"""HEA v1.4 renderer-agnostic avatar expression subsystem."""

from .core import (
    AvatarAssetCatalog, AvatarAssetManifest, AvatarBackend, AvatarBackendError,
    AvatarConfigurationError, AvatarError, AvatarFrame, AvatarInputError,
    AvatarRenderReceipt, AvatarService, ExpressionFrame, ExpressionMapper,
    ExpressionSmoother, ExpressionSmootherConfig, JsonFileAvatarBackend,
    JsonFileAvatarConfig, Viseme, VisemeCue, VisemeTimeline, viseme_blend_shapes,
)

__all__ = [
    "AvatarAssetCatalog", "AvatarAssetManifest", "AvatarBackend", "AvatarBackendError",
    "AvatarConfigurationError", "AvatarError", "AvatarFrame", "AvatarInputError",
    "AvatarRenderReceipt", "AvatarService", "ExpressionFrame", "ExpressionMapper",
    "ExpressionSmoother", "ExpressionSmootherConfig", "JsonFileAvatarBackend",
    "JsonFileAvatarConfig", "Viseme", "VisemeCue", "VisemeTimeline", "viseme_blend_shapes",
]
