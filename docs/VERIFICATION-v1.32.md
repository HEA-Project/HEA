# HEA Verification — v1.32.0

**Release:** 1.32.0
**Increment:** I13 — Workspace Perception Bridge
**Verification date:** 2026-12-29
**Platform:** Arch Linux, Python 3.14.10

## Automated test results

| Verification | Result |
|---|---:|
| Full repository unittest suite | **1,215 passed, 0 failed** |
| Workspace perception bridge tests | 16 passed |
| LM regression tests | 12 passed |
| Vision bytes and transport tests | 14 passed |
| Appraisal/profile/episode manager regressions | Passed in full suite |
| compileall (src and tests) | Passed |
| git diff --check | Passed |

The full suite used an isolated temporary virtual environment at /tmp/hea-132-test-env. It installed argon2-cffi and jsonschema there to satisfy existing encrypted-memory and Fine-C4 test dependencies. No packages were installed into the system Python, and the system package environment was not modified.

## Package build and import

- Wheel: hea-1.32.0-py3-none-any.whl
- Size: 266,704 bytes
- SHA-256: 7ef6c778127625575fa6d3f13cc5e1885b2171e14eac923b82e7aa9aeeac5df3
- Wheel installed into /tmp/hea-132-install and imported successfully.
- Public import smoke test verified hea.__version__ == "1.32.0", WorkspacePerceptionBridge, WorkspaceSignalRule, WorkspaceVisualSignalKind and extended_appraisal_schema.

## I13 verification scope

Synthetic tests cover:

- One explicit capture of an assigned LM workspace area.
- In-memory VisionService analysis and strict workspace-observation JSON parsing.
- Rejection of Markdown/prose, duplicate JSON keys, deeply nested JSON, extra fields, unsupported signal kinds, invalid coordinates and more than 16 signals.
- INFERRED status and frame/observation/signal provenance.
- Preservation of LM privacy-mask IDs, frame dimensions and capture duration.
- Explicit WorkspaceSignalRule appraisals and UNKNOWN values when rules omit a dimension.
- Profile matching and EpisodeManager creation of an enriched episode.
- Unassigned/disabled area boundaries and custom-backend opt-in.
- Absence of image bytes and free-form VLM output from the public result; exact signal/event/appraisal provenance consistency.

## Verification boundaries

- Tests use a synthetic PNG capture backend and fake vision backend; no real desktop screenshot was captured.
- A live llama.cpp vision server and real-world VLM classification quality were not benchmarked.
- The bridge defaults to the built-in loopback-only LlamaCppVisionBackend. Custom backends require explicit allow_custom_backend=True and become the caller's security responsibility.
- VLM classifications remain fallible hypotheses marked INFERRED. No confidence calibration is claimed.
- Appraisal values come only from caller-owned WorkspaceSignalRule configuration; absent values remain UNKNOWN.
- No face, voice, cursor, screen-text, personal attribute or human emotional state is inferred.
- No background capture, persistence, Host action, avatar response or automated regulation was exercised or enabled.
- Passing tests verifies software contracts only; it does not validate psychology, subjective feeling or consciousness.
