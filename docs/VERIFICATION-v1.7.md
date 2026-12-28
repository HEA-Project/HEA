# HEA v1.7.0 — Verification Report

**Release:** 1.7.0 — EFES P1 Appraisal Engine  
**Date:** 2026-12-27  
**Platform:** Arch Linux, Python 3.14.10  
**Project:** /home/mrrat0/Projects/OpenAAI/HEA

## 1. Scope

P1 adds AppraisalEngine, schema definitions, a dimension evaluator protocol, a structured-payload evaluator, appraisal diagnostics and schema lineage. P0 contracts and the legacy efes-affect-v1 engine remain unchanged.

## 2. Dedicated P1 tests

Command:

~~~bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_efes_appraisal.py' -v
~~~

Result: 35 tests passed.

Tests cover schema validation, numeric/categorical/structured values, nested immutable payloads, explicit event type, free-text exclusion, UNKNOWN fallback, source provenance, confidence configuration, evaluator exceptions, sanitized diagnostics, schema lineage and timestamps.

## 3. Full project suite

Command:

~~~bash
PYTHONPATH=/tmp/hea-p0-test-deps:src python3 -m unittest discover -s tests -v
~~~

Result: 402 tests passed; 0 failures. The test suite was run after P0 (367 tests) and P1 (35 tests) were included. Test dependencies are staged only under /tmp/hea-p0-test-deps; the global system Python is not modified.

## 4. Syntax and build

Commands:

~~~bash
PYTHONPATH=src python3 -m compileall -q src tests
python3 -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/hea-p1-dist .
~~~

Results: source and tests compile successfully. Wheel hea-1.7.0-py3-none-any.whl was built (111,855 bytes) and copied to dist/hea-1.7.0-py3-none-any.whl. SHA-256: ae7cad69bdf8cf58e3002ead99ae49795bc390b3e2a17657b58624af589e6954. Importing AppraisalEngine and building the default ten-dimension schema from the wheel succeeded. Seven key Markdown documents were checked for valid local links.

## 5. Scope limitations

- No real LLM or QLoRA was used.
- No user conversation or personal data was used.
- No runtime, memory, avatar, GS or ACP integration was exercised.
- No psychological validity claim is made.
