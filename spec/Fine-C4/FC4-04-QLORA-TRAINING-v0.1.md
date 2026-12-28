# FC4-04 — QLoRA Training Profile

**Version:** 0.1.0
**Status:** training pipeline prepared; no training run has been launched
**Date:** 2026-12-28

## Base model

- Project selection: meta-llama/Llama-3.1-8B (Base, not Instruct).
- The repository and revision must be recorded as an exact immutable commit before training.
- Access and license eligibility are a hard prerequisite. The Llama 3.1 license defines a Licensee as an individual (or employer/entity acting on their behalf) old enough under applicable law to provide legal consent. An adult responsible for the project must review whether an eligible licensee can lawfully authorize this project's use under the actual terms. Do not misstate age or bypass eligibility. If the license does not permit the intended arrangement, stop and choose a different base model. The script's environment gate is only a local acknowledgment, not license acceptance.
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
1. an eligible adult has reviewed and accepted the model license;
2. an immutable base model revision and model access path have been recorded;
3. an accepted dataset and its validation manifest exist;
4. the pilot has a human review and held-out validation/test groups;
5. a Colab GPU session confirms the intended T4 profile.

Training has not been run as part of this specification work.
