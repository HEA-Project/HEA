# HEA Verification v1.30.0

**Status:** Verified on the development host after the final regression run.

## Results

- Full regression suite: **1,179 tests passed**.
- Python compileall for src and tests: passed.
- git diff --check: passed.
- Wheel: hea-1.30.0-py3-none-any.whl, 252,052 bytes.
- Wheel SHA-256: 4afeb98b4008a9b425baae13cc1356e6d71284280aa303716666212bb35da454.
- Wheel archive inspection: passed; contains the expanded LM, LRMM and EFES modules and public exports. Installed-target import smoke test: passed.

## New synthetic coverage

- LM: privacy-mask geometry, redaction before JPEG return, metadata digest, applied-mask IDs and capture duration.
- LRMM: coordinate conversion, signed frame/sample timestamp delta, bounded opt-in history, summary calculations, disabled-by-default history and privacy-mask-aware cursor annotation.
- EFES modulators: fingerprint stability/change detection, reason-coded abstention, one-based stages, outcome classification and profile-chain integrity.
- Sentiment trace: stale/status exclusion reasons, simultaneous exclusion causes, deterministic exclusion ordering, proposal parity and metadata-only diagnostics.

## Platform verification boundaries

Tests use synthetic images and fake OS backends. No real desktop screenshot
was captured and no real system cursor was moved. This report does not claim
that a real Wayland compositor, grim, Hyprland cursor adapter, Windows MSS
capture or Win32 cursor adapter has been exercised end-to-end.

## Interpretation

The cursor path and speed values are geometric diagnostics only. Modulator
coefficients are engineering parameters and synthetic tests do not establish
psychological validity. Sentiment traces explain structured software evidence,
not human feelings.
