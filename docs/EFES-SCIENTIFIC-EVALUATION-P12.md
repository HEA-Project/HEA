# HEA — EFES Scientific Evaluation Protocol (P12)

**Status:** protocol defined; human-subject empirical validation not conducted  
**Baseline:** HEA 1.17.0 / EFES P0–P11

## Purpose

This document defines what a future evaluation can claim. Software verification, synthetic model-behavior testing, public-dataset benchmarking and empirical psychological validation are separate evidence classes. Passing one class does not imply passing another.

## Evaluation tiers

### Tier A — Software correctness

Scope:
- type and schema contracts;
- bounds, invalid inputs, timestamp ordering and UNKNOWN propagation;
- state transitions, persistence, retention and deletion;
- concurrency, rollback and failure handling;
- permission checks, audit integrity and execution-boundary invariants.

Evidence:
- unit and integration tests;
- deterministic fixtures;
- property-based/fuzz testing with bounded synthetic inputs;
- reproducible stress runners;
- package and dependency verification.

Claim permitted: the tested software behaviors and stated invariants passed under the declared environment.

Claims not permitted: the model is psychologically valid, conscious, emotionally experienced or clinically useful.

### Tier B — Computational behavior

Scope:
- repeatability under fixed synthetic inputs;
- bounded dynamics and response sensitivity;
- parameter ablations and stability analysis;
- UNKNOWN and missing-evidence behavior;
- task-specific benchmarks on public datasets after license review.

For dataset classification/regression:
- freeze dataset version and preprocessing;
- define the target label as an annotator-provided dataset label, not an internal emotional fact;
- split by source entity (author, dialogue, speaker, actor or session) to avoid leakage;
- report macro-F1, class-wise precision/recall, confusion matrix and support per class;
- report Brier score/ECE only when probabilistic outputs and an independent calibration split exist;
- report abstention rate and error distribution;
- document annotation perspective and agreement, where available;
- compare to simple baselines and avoid training/test contamination.

For dynamics:
- report bounds, convergence/divergence, sensitivity to every configured coefficient and time constant;
- include ablation of each modulator and dependency;
- measure change under missing, conflicting and UNKNOWN evidence;
- run repeated seeds/fixtures if randomness is later introduced;
- preserve complete configuration and algorithm version with every result.

A dataset score measures performance on that dataset/task under its annotation convention. It does not measure whether HEA feels the target emotion or can infer a user's private state.

### Tier C — Empirical human-subject validation

Not performed in this project phase. Any future work involving participants requires a separate protocol and independent ethical review before recruitment or data collection. At minimum:

- consent, transparent purpose and withdrawal process;
- data minimization, access control, retention and deletion rules;
- clear definition of the construct and measurement instrument;
- representative sampling justification and subject-independent analysis;
- assessment of annotator/measurement reliability and uncertainty;
- independent review and predeclared analysis;
- no diagnosis, therapeutic use, employment/school decisions or consequential profiling based on this system.

P12 does not authorize collection of private user data or emotional profiling. Public benchmark annotations must not be used as a proxy for consent to analyze product users.

## Reporting requirements

Every evaluation report must state:
1. release, commit or source-tree snapshot identifier (when available), algorithm/config versions and environment;
2. test or dataset version, licensing status and provenance;
3. sample selection, split method, class distribution and preprocessing;
4. metrics, uncertainty intervals and abstention behavior;
5. failed cases, limitations and scope of generalization;
6. whether the result is software-only, computational benchmark or human-subject evidence.

Follow the risk-management practice of documenting intended use, measurement context, benchmark limits and the uncertainty of outputs. NIST AI RMF 1.0's Measure function emphasizes repeatable test/evaluation/verification/validation, reporting and context-sensitive interpretation.

## P12 completion decision

P12 is complete as a research review and evaluation-protocol phase. Tier A has software evidence from existing regression tests. Tier B currently has synthetic test scenarios only; no public dataset benchmarking has yet been executed. Tier C is not performed. No psychological validity claim is made.
