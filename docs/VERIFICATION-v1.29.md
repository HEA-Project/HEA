# HEA Verification v1.29.0

**Status:** Verified on the development host; platform-level screenshot and cursor movement still require manual smoke tests.

## Results

- Full regression suite: **1,168 tests passed**.
- `compileall` for `src` and `tests`: passed.
- `git diff --check`: passed.
- Wheel `hea-1.29.0-py3-none-any.whl`: built and inspected; all new Python modules are included. The cursor theme remains an external, explicitly located GPL-3.0 asset directory.
- Tests used fake desktop backends; no real screenshot was captured and no system cursor was moved.

## New test coverage

- `tests/test_efes_modulators.py`: structured context normalization, UNKNOWN abstention, INFERRED propagation, provenance, range checks and pipeline order.
- `tests/test_efes_sentiment_trace.py`: diagnostic trace totals, stale evidence exclusion, proposal parity and metadata-only output.
- `tests/test_desktop_lm.py`: bounded area capture with synthetic images and fake capture backend.
- `tests/test_desktop_lrmm.py`: pointer scope, disabled-by-default movement, area bounds, rate limiting and asset allowlist.
- `tests/test_desktop_integration.py`: dependency ordering and exact LM instance binding.
- `tests/test_vision_bytes.py`: in-memory image normalization and local VLM handoff without temporary files.

## Platform verification boundaries

No real desktop screenshot was captured and no real cursor was moved during tests. The OS backends are implemented but require manual smoke testing in their target environments:
- Linux Wayland: grim capture and Hyprland pointer adapter.
- Windows: MSS capture and Win32 pointer adapter.

The tests establish behavior under fake backends, not end-to-end compositor or Windows desktop compatibility.

## EFES interpretation

Modulator gains are engineering coefficients. Synthetic test success does not establish psychological validity or model subjective experience. Sentiment traces explain structured software evidence and do not represent human sentiment.
