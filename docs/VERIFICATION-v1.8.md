# HEA v1.8.0 — Verification Report

**Release:** 1.8.0 — EFES P2 Emotion Episode Core  
**Date:** 2026-12-27  
**Platform:** Arch Linux, Python 3.14.10

## 1. Dedicated P2 tests

Command:

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_episodes.py' -v
~~~

Result: 33 tests passed.

Coverage includes component data, unknown-status preservation, JSON serialization, deep immutability, source profile references, lifecycle transitions, terminal-state restrictions, timestamps and bounded history.

## 2. Full project suite

Result: 435 tests passed; 0 failures. The full suite includes 39 P0 contract tests, 35 P1 appraisal tests, 33 P2 episode tests and the existing HEA tests. The suite uses the temporary dependency target at /tmp/hea-p0-test-deps. Global Python packages are not modified.

## 3. Build

Source and tests compile successfully. Wheel hea-1.8.0-py3-none-any.whl was built (116,449 bytes) and copied to dist/hea-1.8.0-py3-none-any.whl. SHA-256: 5250d36bc15b53cd9e8d38fb3abffae6a287ecefdd98876c10cfd2a5e31929b8. Importing the episode API from the wheel succeeded. Eight key documentation files passed local-link validation.

## 4. Scope limitations

P2 does not implement episode concurrency, graph edges, mood, persistent storage, LLM integration or external actions. No psychological validity or subjective-experience claim is made.
