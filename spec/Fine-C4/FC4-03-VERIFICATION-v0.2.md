# FC4-03 — Verification Report v0.2

**Date:** 2026-12-28
**Implementation commit:** see Git history
**Scope:** local source, schema, prompt, notebook and deterministic rights-gate verification.

## Results

- Full HEA unit test suite: **1,124 tests passed**, zero failures and errors.
- Fine-C4 teacher pipeline tests: **6 passed**.
- All Fine-C4 JSON Schemas were parsed and checked with Draft 2020-12 validation.
- Every Python script under `scripts/fine_c4/` parsed successfully.
- All code cells in `FC4-03-Teachers-T4.ipynb` parsed successfully (16 notebook cells, 11 code cells).
- All teacher runner CLI parsers returned help successfully.
- `run_teachers.py --stage plan` reported 30 unique scenarios and the intended three teacher models with sequential 4-bit NF4 loading.
- The Colab setup cell validates archive paths and extracts the source ZIP into the temporary runtime; persistent dataset outputs are directed to Google Drive.
- The source bundle helper excludes Git metadata, caches, virtual environments, common secret files and model-weight binaries.
- Rights finalization was exercised with a temporary synthetic candidate: the default placeholder approval was rejected without producing output; an explicit, hash-bound approval produced a verified fixture.
- `git diff --check` passed.

## Test coverage added

1. The scenario catalog contains exactly 30 unique scenario IDs across six domains.
2. The JSON output extractor accepts one JSON object and rejects a response with no JSON object.
3. Episode and teacher-review hash bindings validate without a circular provenance dependency.
4. A review against a modified episode fails the exact input SHA-256 check.
5. Teacher model IDs are pinned to the three configured public repositories.
6. The rights approval gate fails closed on the default reject template and accepts only a completed, hash-bound approval record.

## Not executed

- No teacher model weights were downloaded.
- No local or Colab model inference was run.
- No candidate episodes or real teacher reviews have been generated.
- No real rights decision has been made or marked verified.
- No SFT dataset has been built from real teacher outputs.
- No QLoRA training or GGUF export was run.

These are runtime milestones, not implementation claims. The first actual model execution should be the one-scenario smoke test in `notebooks/Fine-C4/FC4-03-Teachers-T4.ipynb`, on a T4 runtime, before attempting the full 30-scenario pilot.
