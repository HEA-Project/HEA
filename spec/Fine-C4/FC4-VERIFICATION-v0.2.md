# Fine-C4 — Verification Report v0.2

**Date:** 2026-12-28
**Repository package version:** 1.28.0
**Scope:** local implementation and offline tests only

## FC4-03 — Dataset engineering

Implemented:
- episode/review JSONL reader and canonical SHA-256 hashing;
- Draft 2020-12 JSON Schema validation;
- semantic checks for accepted status, verified rights, exactly three teacher roles, step order, declared goals, action-target allowlist and action budget;
- review checks bound to the exact episode hash, requiring a critic and adjudicator ACCEPT;
- deterministic scenario-group splitting into train, validation and test;
- prompt-completion generation where only the current decision and action are labels.

Validation performed:
- generated a temporary, synthetic-only fixture of 12 episodes and 24 review records;
- all 12 episodes and 24 reviews passed schema and semantic validation with zero issues;
- dataset builder emitted 30 train, 3 validation and 3 test transitions;
- 10 scenario groups assigned to train, one to validation and one to test;
- temporary fixture lives under /tmp and is not a project training corpus.

Not complete:
- no real teacher service/provider selected or called;
- no actual teacher model identity, license, rights or retention record;
- no accepted real pilot corpus.

## FC4-04 — QLoRA

Implemented:
- NF4 4-bit double-quantized training profile;
- FP16 compute, LoRA rank 16 / alpha 32 / dropout 0.05;
- prompt tokens masked from loss; only decision/action completion is trained;
- per-device batch 1, gradient accumulation 8, gradient checkpointing and paged AdamW 8-bit;
- dataset hash checks, immutable model revision resolution, T4 identity and VRAM guards;
- Colab notebook with Drive, secrets, hardware and artifact gates.

Not complete:
- no Llama weights downloaded;
- no Colab run, GPU memory measurement, training loss, validation score or adapter produced.

## FC4-05 — GGUF export

Implemented:
- converter wrapper for HF base to F16 GGUF, base quantization to Q4_0, and PEFT adapter conversion to F16 GGUF;
- output manifest with hashes and byte sizes.

Not complete:
- no llama.cpp build run for this project;
- no model or adapter exported or loaded.

The deliverable is a Q4_0 base plus an F16 LoRA adapter, not one merged Q4_0 file.

## FC4-06 — HEA integration

Implemented:
- loopback-only llama.cpp raw completion adapter that uses the FC4 Base prompt protocol;
- HEARuntime factory for the Base completion backend;
- bounded AutonomyDecisionContext;
- AutonomyDecisionController returning a validated, immutable-by-convention typed proposal;
- rejection of undeclared goals, unsupported reason codes, invalid uncertainty, extra output fields, forbidden target/action pairs, and execution/credential parameter keys;
- no direct OS, network, filesystem, tool or ACP action-execution interface.

Not complete:
- no trained model or GGUF pair available to load;
- no real-model inference test;
- no complete scheduler-driven autonomous loop;
- no claim of free will, subjective experience or complete autonomy.

## Tests

- compileall over src, tests and Fine-C4 scripts: PASS.
- Completion backend tests: 4/4 PASS.
- Decision controller tests: 8/8 PASS.
- Existing LLM tests: 30/30 PASS.
- Existing runtime tests: 25/25 PASS.
- Dataset pipeline fixture: 12/12 episodes valid, 24/24 reviews valid, zero validator issues.
- Colab, CUDA, T4 training and export have not been executed.

See FC4-VERIFICATION-v1.28.0.md for final regression, package build and isolated import verification.
