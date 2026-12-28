# HEA 1.24.0 — I5 Verification Report

**Environment:** Arch Linux x86_64, Python 3.14.10  
**Increment:** I5 AffectiveRepresentation  
**Backup before I5–I8 work:** /home/mrrat0/HEA-I5-I8-prechange-20261228-114955.tar.gz  
**Backup SHA-256:** 66c8eb3af5d950ad415157245d6d587cd8b1fef7a20e53af8f7eacb68b041930

## I5 tests

Command:

    PYTHONPATH=src:.test-deps python3 -m unittest tests.test_efes_representation -v

Result: **25 tests passed**.

Coverage includes all eight source families, unavailable versus empty input, UNKNOWN and INFERRED evidence, stale/future timestamps, active/expired filtering, incompatible schema rejection, deep immutability, deterministic IDs, tamper-detecting round trips, capacity bounds, and no raw payload copying.

## Full regression

    python3 -m compileall -q src tests scripts scanv.py
    PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v

Result: **980 tests passed, 0 failures, 0 errors** (8.508 seconds).

## Limitations

- Synthetic software verification only; no Tier B computational benchmark or Tier C human-subject validation was performed.
- I5 is a pure in-memory read-only builder; P10 persistence and Host integration remain for I8.
- LLM training/inference and hardware acceleration are outside I5.
