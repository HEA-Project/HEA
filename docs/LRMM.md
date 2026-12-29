# Lursor MiniModule (LRMM)

**Module ID:** `desktop.lrmm`
**Version:** 1.1.0
**Status:** implemented as an assigned-area cursor observation module with optional bounded movement.

## Purpose

Lursor MiniModule provides HEA with a typed snapshot of the on-screen pointer in the configured Lorkspace. It requires an active LM instance and is limited to the areas assigned to that exact LM instance.

LRMM can observe pointer coordinates. Pointer movement is a separate opt-in capability and is disabled by default. LRMM does not click, type, scroll, drag, launch applications, invoke shell commands supplied by a model, or modify the operating-system-wide cursor theme.

## Dependencies and limits

- One LRMM instance is bound to exactly one LM instance/workspace.
- The pointer must be inside an LM-assigned area before its position is exposed.
- A requested destination must be inside the named assigned area.
- Movement requires both `enabled=True` and `allow_movement=True`.
- Movement is rate-limited to 1–30 operations per second.
- LRMM has no background pointer polling.
- LRMM does not expose click or keyboard methods.

The Host registration helper records a hard dependency: `desktop.lrmm` starts after `desktop.lm` and stops before it.

## Backends

### Linux / Hyprland / Wayland

Use `HyprlandCursorBackend`. It uses `hyprctl cursorpos -j` for observation and the fixed `hyprctl dispatch movecursor X Y` dispatcher for movement. It requires an active Hyprland Wayland session.

### Windows

Use `Win32CursorBackend`, which wraps the native `GetCursorPos` and `SetCursorPos` APIs. It is available only on Windows.

Other platforms can provide an injected backend implementing `get_position()` and `move_to(x, y)`.

## Cursor assets

The theme assets are located at:

`assets/lrmm/Bibata-Modern-Ice/`

LRMM resolves a strict allowlist of cursor PNG names and rejects path traversal, symbolic links and oversized/non-PNG assets. In a source checkout it locates this directory automatically; installed deployments can pass `CursorTheme(assets_root=...)` with the absolute `assets/lrmm` directory. The bundled icons are not copied or relicensed by HEA.

**Credits and license:** Bibata cursor artwork by Abdulkaiz Khatri, from the Bibata_Cursor project. The assets are distributed under GPL-3.0; see `assets/lrmm/LICENSE` and `assets/lrmm/CREDITS`. Preserve the license and attribution when redistributing the assets or a combined distribution containing them.

LRMM can overlay the selected Bibata icon onto an in-memory LM WorkspaceFrame, but only when the pointer is inside that frame's assigned area. The overlay is scaled to the normalized screenshot and returned as a new frame. LRMM does not install or modify the operating-system-wide cursor theme.

## Example

```python
from hea.desktop import (
    CursorConfig,
    HyprlandCursorBackend,
    LorkspaceModule,
    LRMM,
    WorkspaceArea,
    WorkspaceConfig,
    WorkspaceRect,
    register_desktop_modules,
)
from hea.core import HEAConfig, Host

lm = LorkspaceModule(
    WorkspaceConfig(
        workspace_id="linux:hyprland:main",
        areas=(
            WorkspaceArea("main-work-area", WorkspaceRect(0, 0, 1920, 1080)),
        ),
        enabled=True,
    ),
    backend=...,  # e.g. GrimCaptureBackend()
)

lrmm = LRMM(
    lm,
    HyprlandCursorBackend(),
    CursorConfig(enabled=True, allow_movement=False),
)

host = Host(HEAConfig())
register_desktop_modules(host, lm, lrmm)
# await host.start()

# Once both modules are running:
# pointer = lrmm.observe(icon_name="left_ptr")
# Movement remains unavailable unless allow_movement=True is explicitly set.
```

Use actual desktop geometry rather than copying the illustrative coordinates. Keep `allow_movement=False` unless pointer movement is an intended, reviewed feature.

## API

- `CursorConfig`: observation and movement switches plus rate limit.
- `CursorSnapshot`: workspace, assigned area, coordinates, timestamp and icon key.
- `CursorTheme.resolve(icon_name)`: returns one allowlisted asset path.
- `LRMM.observe()`: reports the pointer only when it is inside an assigned area.
- `LRMM.annotate_frame(frame)`: overlays the selected cursor icon only when the pointer is inside that frame's assigned area.
- `LRMM.move_to(x, y, area_id=...)`: moves only when the explicit movement switch is enabled.
- `register_desktop_modules(host, lm, lrmm)`: registers LM and LRMM before Host startup.

## Security boundary

The cursor is an input-adjacent resource. LRMM's current implementation deliberately stops at pointer observation and movement. It does not include clicking, typing, scrolling, arbitrary commands, window selection or an autonomous agent loop. Future interaction features require separate contracts, permission scopes, audit events, user approval and tests.

## Tests

```bash
PYTHONPATH=src python -m unittest tests.test_desktop_lrmm tests.test_desktop_integration -v
```

All current tests use a fake cursor backend; they do not move the actual system pointer.

## I12 — Frame-plane mapping and bounded cursor history (HEA 1.30.0)

LRMM.map_to_frame(frame, snapshot=None) converts a desktop CursorSnapshot
to a CursorFramePosition associated with that exact frame and area. The
result contains integer pixel coordinates plus normalized x and y
fractions in [0, 1), along with a signed frame_time_delta_ms measuring the
cursor sample time relative to the frame timestamp. Positive values indicate
that the cursor sample is newer than the image. This avoids callers independently reimplementing
multi-monitor offsets or screenshot scaling. A supplied snapshot must belong
to the same workspace and area as the frame.

Example:

    sample = lrmm.observe()
    mapped = lrmm.map_to_frame(frame, sample)
    print(mapped.x_px, mapped.y_px)
    print(mapped.normalized_x, mapped.normalized_y)

Optional cursor history is explicitly bounded and disabled by default:

    lrmm = LRMM(
        lm,
        cursor_backend,
        CursorConfig(enabled=True, history_capacity=64),
    )

When history_capacity is non-zero (maximum 512), only explicit calls to
observe() append samples. There is no timer, polling task or background
collector. motion_summary() reports sample count, elapsed time, path length,
net displacement, average path speed and maximum segment speed. These are
geometric measurements in desktop pixels, not intent or behavior labels.
clear_history() deletes the in-memory sample window; stop() clears it as well.
The default capacity of zero keeps no sample history.

LRMM will not draw a cursor overlay within a configured LM privacy mask, and
annotated frames preserve the source frame's capture duration and applied-mask
metadata. Mapping and history do not enable pointer movement; movement remains
a separate opt-in capability.
