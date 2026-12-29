# KPSP assets

**Asset set:** HEA KPSP 0.2.0  
**Purpose:** Static resources for the Kernel Panic Security Protocol emergency screen and recovery flow.

## Existing assets retained

- ascii_art.txt — Tux artwork.
- message.txt — original short fallback message, retained unchanged for compatibility.
- qr_code.txt — QR code rendered as Unicode upper/lower half-block characters.

The QR artwork was decoded locally. Its payload is recorded in qr_payload.txt. No QR payload data or incident details are sent to a server by KPSP.

## Runtime assets

- screen-theme.json — blue high-contrast emergency-screen palette and behavior defaults.
- screen-message.en.txt and screen-message.es.txt — localized emergency message templates.
- incident-catalog.json — stable incident codes with implementation status.
- incident.schema.json — bounded incident-record schema.
- recovery-checklist.md — local operator recovery procedure.
- screen-layout.md — emergency-screen information hierarchy.
- asset-manifest.json — SHA-256 hashes for the static assets, excluding the manifest itself.

The assets are loaded from the repository during development and included under share/hea/kpsp in the built distribution.

## Rendering and privacy rules

1. Use the blue background and white high-contrast foreground from screen-theme.json.
2. Render only validated incident fields and fixed catalogue copy.
3. Never show raw exception text, tracebacks, prompts, model output, user data, credentials or decrypted memory.
4. Keep the QR code static and local. It contains a documentation URL, not incident telemetry.
5. If Tkinter or the display server is unavailable, print a localized terminal fallback.

## Implementation boundary

The supervisor, worker IPC, event-loop heartbeat, incident model, latch, persistence and screen renderer live in src/hea/kpsp/. Both supported CLI launchers integrate KPSP by default on POSIX systems. Dedicated security/audit/memory/module detectors and non-POSIX support remain outside v0.2.0.
