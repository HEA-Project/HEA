# HEA v1.9.0 — Verification Report

**Release:** 1.9.0 — EFES P3 Emotion Graph  
**Date:** 2026-12-27  
**Platform:** Arch Linux, Python 3.14.10

## 1. Dedicated P3 tests

Command:

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_graph.py' -v
~~~

Result: 28 tests passed.

Coverage includes endpoints, typed relations, symmetric deduplication, concurrent active episodes, lifecycle/supersedes checks, component overlap/conflict, context sharing, unknown references, graph revisions, serialization and active-episode bounds.

## 2. Full project suite

Result: 463 tests passed; 0 failures. The full suite includes all earlier P0/P1/P2 tests plus 28 P3 graph tests. The suite uses temporary dependency packages at /tmp/hea-p0-test-deps, not global system Python.

## 3. Build

Source and tests compile successfully. Wheel hea-1.9.0-py3-none-any.whl was built (120,924 bytes) and copied to dist/hea-1.9.0-py3-none-any.whl. SHA-256: b3c9a5ba6dfbff67e10b465fb2552afe28005f9b43211259d38909a247b6747e. Public graph classes imported successfully from the wheel and an empty graph was constructed. Nine documentation files passed local-link validation.

## 4. Scope limitations

P3 does not infer relations, learn graph topology, implement a causal theory, persist graph state or integrate with the HEA runtime. No subjective-experience or psychological-validity claim is made.
