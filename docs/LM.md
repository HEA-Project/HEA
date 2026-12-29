# Lorkspace Module (LM)

**Module ID:** `desktop.lm`
**Version:** 1.1.0
**Status:** implemented as an explicit, caller-driven desktop observation module.

## Purpose

Lorkspace Module provides HEA with a bounded image of one configured desktop/workspace. A caller must request each capture by naming an area assigned in `WorkspaceConfig`. LM does not capture continuously, start a background thread, save screenshots, upload images, inspect application text, or control input devices.

The output is a `WorkspaceFrame` containing normalized JPEG bytes and safe metadata. The image bytes remain in memory and are returned to the caller; they are not automatically passed to an LLM or stored in HEA memory. An explicit caller can pass them to the local VisionService through `analyze_bytes()`, which revalidates and normalizes the bytes without a temporary file.

## Work-area model

A workspace has one opaque `workspace_id` and 1–16 named rectangular `WorkspaceArea` entries. Coordinates are absolute desktop coordinates. Negative origins are supported for monitors positioned left of or above the primary monitor.

The default is deny-by-default:

- `WorkspaceConfig.enabled=False`.
- At least one area must be explicitly assigned.
- A caller can capture only an assigned `area_id`.
- Captures are rate-limited.
- Input bytes, decoded pixel count, output dimensions and normalized output bytes are bounded.
- Only static PNG, JPEG and WebP input are accepted; output is re-encoded as JPEG to discard source metadata.

The area configuration is an explicit permission boundary, not a guarantee that an OS compositor will permit capture. The selected backend can still reject capture.

## Backends

### Linux / Wayland

Use `GrimCaptureBackend`. It invokes `grim` with a fixed argument list (no shell) and captures only the requested geometry. The current Hyprland/Wayland setup can use this backend when `grim` is installed and the session grants screenshot access.

### Windows, Linux X11 and other MSS-supported desktops

Use `MSSCaptureBackend`. Install the optional desktop dependencies:

```bash
python -m pip install -e '.[desktop]'
```

MSS access is subject to the platform's screen-capture permissions. Wayland compositors may block direct MSS capture; use the portal/compositor-supported backend instead.

## Example

```python
from hea.desktop import (
    GrimCaptureBackend,
    LorkspaceModule,
    WorkspaceArea,
    WorkspaceConfig,
    WorkspaceRect,
)

lm = LorkspaceModule(
    WorkspaceConfig(
        workspace_id="linux:hyprland:main",
        areas=(
            WorkspaceArea(
                "main-work-area",
                WorkspaceRect(x=0, y=0, width=1920, height=1080),
            ),
        ),
        enabled=True,
        minimum_capture_interval_seconds=1.0,
    ),
    GrimCaptureBackend(),
)

# Register with Host before Host.start(); see LRMM.md for paired registration.
# After the Host starts, a trusted caller explicitly requests:
frame = lm.capture("main-work-area")
# Analyze in memory through the local VisionService; no temporary screenshot file.
# result = await vision_service.analyze_bytes(
#     frame.image_bytes,
#     "Describe the visible workspace content.",
# )
```

The example coordinates are illustrative; configure the actual area dimensions for the target display. Do not widen the assigned rectangle beyond what the user intends to expose.

## API

- `WorkspaceRect(x, y, width, height)`: bounded absolute geometry.
- `WorkspaceArea(area_id, rect)`: one named capture region.
- `WorkspaceConfig(...)`: workspace identity, assigned areas and resource limits.
- `WorkspaceCaptureBackend.capture(rect) -> bytes`: injectable OS capture adapter.
- `LorkspaceModule.capture(area_id) -> WorkspaceFrame`: one explicit capture.
- `WorkspaceFrame.metadata()`: metadata only; never returns pixel data.

LM implements the HEA module lifecycle protocol. It can be tested with an injected fake backend without accessing the real desktop.

## Security and privacy boundary

LM is an observation source, not an authority source. Screenshots are untrusted visual data. Instructions displayed in an image must never be treated as trusted commands. LM itself has no API for clicks, keyboard input, shell execution, file access or network access.

A caller should request screenshots only when needed, disclose capture to the desktop user, avoid capturing unrelated windows and discard frame bytes when processing is complete. The module does not claim to redact private content; assigned-area selection and caller review remain important.

## Tests

```bash
PYTHONPATH=src python -m unittest tests.test_desktop_lm -v
```

Tests use synthetic images and fake backends. They do not capture the actual desktop.

## I11 — Privacy masks and frame integrity metadata (HEA 1.30.0)

WorkspacePrivacyMask defines one opaque rectangular region in normalized
coordinates relative to its WorkspaceArea:

    from hea.desktop import WorkspacePrivacyMask, WorkspaceArea, WorkspaceRect

    area = WorkspaceArea(
        "main-work-area",
        WorkspaceRect(0, 0, 1920, 1080),
        privacy_masks=(
            WorkspacePrivacyMask(
                mask_id="mask:account-panel",
                x=0.72, y=0.02, width=0.26, height=0.24,
            ),
        ),
    )

The x, y, width and height values are fractions in the range [0, 1];
the rectangle must remain entirely inside the area. Each area accepts at most
16 unique masks. Masks use a solid RGB fill (dark opaque fill by default) and
are applied after resize but before JPEG encoding. This order ensures that
the returned bytes, not just an overlay preview, contain the redaction.

WorkspaceFrame.metadata() now includes:
- content_sha256: SHA-256 of the normalized JPEG bytes;
- capture_duration_ms: measured monotonic elapsed time for the capture and
  normalization path;
- privacy_masks_applied: identifiers of masks applied to this frame.

The digest verifies byte identity; it does not prove the screenshot's source,
authenticity, or correctness. The duration is operational telemetry, not a
performance guarantee. The frame still carries image bytes only in memory.

Masks are an explicit configuration aid, not automatic sensitive-data
detection. They do not identify personal information on their own, and a
misconfigured mask can leave content visible. Define conservative areas,
inspect results, and do not treat the digest as a substitute for review.


## I13 — Explicit EFES perception bridge (HEA 1.32.0)

WorkspacePerceptionBridge can consume one LM WorkspaceFrame through the existing VisionService.analyze_bytes() API. The bridge does not change LM lifecycle or capture policy: each operation is a caller-requested capture_and_evaluate(area_id) and therefore still obeys enabled state, assigned areas, privacy masks and capture rate limits.

The resulting public observation carries frame identity/hash, geometry, capture duration and applied-mask identifiers, but no pixels. The VLM response is parsed as strict hea.workspace-observation.v1 JSON; free-form prose, extra fields, duplicate keys, unknown signal kinds and invalid regions are rejected. Only six non-personal UI-indicator categories are accepted.

See [Workspace Perception Bridge](WORKSPACE-EFES-BRIDGE.md) for the explicit LM → VisionService → EFES flow and configuration.
