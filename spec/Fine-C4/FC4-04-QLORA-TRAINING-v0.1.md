# FC4-04 — QLoRA Training Profile

**Version:** 0.1.0
**Status:** training pipeline prepared; no training run has been launched
**Date:** 2026-12-28

## Base model

- Project selection: Qwen/Qwen3-8B-Base (pretrained Base, not Instruct), published under Apache License 2.0.
- The repository and revision must be recorded as an exact immutable commit before training.
- Qwen3-8B-Base is listed under Apache License 2.0 rather than a model-specific gated license. Follow Apache 2.0 conditions, retain applicable notices and the exact model revision, and review the upstream model card before distribution. No Llama-specific eligibility gate is required for this selected base.
- Do not put access tokens into source files, notebooks, logs or dataset manifests. In Colab, use a secret manager and never print the token.

## Initial T4 profile

- QLoRA with 4-bit NF4 weights, double quantization, FP16 compute.
- LoRA rank 16, alpha 32, dropout 0.05.
- Target modules: q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj.
- Per-device batch 1; gradient accumulation 8; gradient checkpointing.
- Paged AdamW 8-bit optimizer.
- Initial maximum sequence length 1024; no silent truncation.
- Train and validation split required; independent test split stays untouched until model selection.
- Initial one epoch is a smoke/pilot run only. Tune learning rate, rank, sequence length and epochs from measured validation metrics, not assumptions.

Colab T4 offers 16 GB of VRAM when assigned, but GPU type and availability can vary under Colab quotas. The training script checks CUDA, GPU identity and memory before loading weights. It refuses to silently run the T4 profile on a different or smaller GPU.

## Training labels and loss

The dataset builder emits prompt-completion records for a plain causal model. The custom collator assigns label -100 to prompt tokens and trains loss only on the target JSON decision/action. The current step's outcome is not included in that target. Outcomes from preceding steps may appear in observed history.

This avoids assuming the chat template of an Instruct model. It does not imply that a next-action model can autonomously operate without a runtime, state machine, memory, scheduler or capability checks.

## Reproducibility and artefacts

The training script verifies JSONL file hashes against manifest.json, records base revision, package/GPU details, peak VRAM, dataset hash, adapter config, train metrics, validation metrics and checkpoint state. It stores a PEFT/Safetensors adapter. It does not create GGUF.

## Files

- scripts/fine_c4/train_qlora.py
- spec/Fine-C4/requirements-colab.txt
- notebooks/Fine-C4/FC4-04-QLoRA-T4.ipynb

## Gate to run training

Do not begin until:
1. the Qwen model card and Apache 2.0 license have been reviewed and the exact immutable base revision recorded;
2. an accepted dataset and its validation manifest exist;
3. the pilot has human review and held-out validation/test groups;
4. a Colab GPU session confirms the intended T4 profile.

Training has not been run as part of this specification work.
