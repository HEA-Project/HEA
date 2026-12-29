"""Explicit, bounded desktop observation and cursor modules for HEA."""
from .lm import (
    LorkspaceModule, WorkspaceArea, WorkspaceBackendError,
    WorkspaceCaptureBackend, WorkspaceConfigurationError,
    WorkspaceDependencyError, WorkspaceError, WorkspaceFrame,
    WorkspaceRect, WorkspaceConfig, WorkspacePrivacyMask,
    GrimCaptureBackend, MSSCaptureBackend,
)
from .lrmm import (
    CursorBackend, CursorConfig, CursorError, CursorOutsideAssignedAreaError,
    CursorPermissionError, CursorSnapshot, CursorFramePosition,
    CursorMotionSummary, CursorHistory, CursorTheme, CursorThemeError,
    HyprlandCursorBackend, LRMM, Win32CursorBackend,
)
from .integration import register_desktop_modules

__all__ = [
    "LorkspaceModule", "WorkspaceArea", "WorkspaceBackendError",
    "WorkspaceCaptureBackend", "WorkspaceConfigurationError",
    "WorkspaceDependencyError", "WorkspaceError", "WorkspaceFrame",
    "WorkspaceRect", "WorkspaceConfig", "WorkspacePrivacyMask", "GrimCaptureBackend",
    "MSSCaptureBackend", "CursorBackend", "CursorConfig", "CursorError",
    "CursorOutsideAssignedAreaError", "CursorPermissionError",
    "CursorSnapshot", "CursorFramePosition", "CursorMotionSummary",
    "CursorHistory", "CursorTheme", "CursorThemeError",
    "HyprlandCursorBackend", "LRMM", "Win32CursorBackend",
    "register_desktop_modules",
]
