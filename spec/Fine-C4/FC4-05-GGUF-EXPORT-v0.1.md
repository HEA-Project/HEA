# FC4-05 — GGUF Export

**Version:** 0.1.0
**Status:** exporter prepared; no model artefacts exported
**Date:** 2026-12-28

## Export strategy

The deliverable is deliberately a pair:
1. Original Qwen3-8B-Base snapshot quantized to GGUF Q4_K_M.
2. Fine-C4 PEFT LoRA adapter converted to GGUF F16.

This does not claim that the LoRA adapter has been merged into one Q4_K_M model file. Keeping the adapter separate makes the export process practical on Colab T4: conversion of the full 8B base into an intermediate F16 GGUF can require substantial RAM/disk, and adapter conversion is a separate operation.

## Required tools

A local clone of the official llama.cpp repository with:
- convert_hf_to_gguf.py
- convert_lora_to_gguf.py
- a built build/bin/llama-quantize

The script converts the original HF base weights to F16 GGUF, quantizes that base to Q4_K_M, converts the PEFT adapter to GGUF F16 and writes SHA-256 hashes plus byte sizes into hea-fc4-export-manifest.json.

## Run

~~~bash
python scripts/fine_c4/export_gguf.py \
  --llama-cpp-dir /path/to/llama.cpp \
  --base-model-dir /path/to/Qwen3-8B-Base \
  --adapter-dir /path/to/hea-fc4-adapter \
  --output-dir /path/to/hea-fc4-gguf
~~~

Use the original base snapshot matching the adapter's recorded commit, not a newer revision. Keep an independent copy of the adapter, training metadata and base snapshot.

## Runtime

Serve the Q4_K_M base with the matching LoRA adapter through llama.cpp's LoRA support. Verify the server's load log and run decision-contract smoke tests before connecting it to the HEA runtime.

## Gate

No exported file is committed or represented as complete until:
- base revision matches training metadata;
- both files are non-empty and have recorded SHA-256;
- llama.cpp loads the base and LoRA pair;
- a deterministic inference smoke test returns parseable JSON;
- output is tested against the HEA decision schema and safety boundary.
