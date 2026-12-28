# v0.9.0 verification record

## Scope

Evidence-based technical identity profile, persistence integration and regression tests using synthetic encrypted-memory records only.

## Checks

- `python -m compileall -q src tests`
- Identity-specific unittest suite: 28 tests.
- Full regression suite: 209 tests passed in 1.590 seconds; extracted archive run: 209 tests passed in 1.674 seconds.
- Wheel built with local setuptools (no network isolation), installed into an isolated target, and passed import, version, encrypted-memory identity submit/reload and CLI help smoke checks.
- Extracted source archive regression suite: 209 tests passed (recorded below after archive validation).

## Security-specific coverage

- Exact record-version evidence references.
- Distinct supporting records and observation-span threshold.
- Confidence threshold and contradiction handling.
- SECRET evidence rejection and memory-kind allowlist.
- No duplicate evidence version with conflicting relations.
- Explicit revision, evidence merge and retirement lifecycle.
- Reload of encrypted claims, revalidation of referenced evidence and confidence consistency, and INVALIDATED state when evidence is missing or inconsistent.
- Failed initial write and failed revision do not alter live in-memory profile.
- Strict schema, attribute and retained-claim count validation.

## Limitations

This is a host-library authorization mechanism, not an OS sandbox. A trusted component with access to the unlocked database can insert a forged identity source record. The profile does not automatically generate claims. Confidence is a heuristic. Default two-day policy is covered by a rejection test; successful two-day evidence must be established by a real deployment over time.
