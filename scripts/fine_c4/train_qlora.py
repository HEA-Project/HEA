from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import re
from pathlib import Path
import sys
from typing import Any


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                value = json.loads(line)
                if not isinstance(value, dict) or not isinstance(value.get("prompt"), str) or not isinstance(value.get("completion"), str):
                    raise ValueError(f"{path}:{number}: expected prompt/completion object")
                rows.append(value)
    return rows


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class DecisionDataset:
    def __new__(cls, rows, tokenizer, max_length):
        import torch

        class _Dataset(torch.utils.data.Dataset):
            def __init__(self):
                self.items = []
                rejected = []
                for index, row in enumerate(rows):
                    prompt_ids = tokenizer(row["prompt"], add_special_tokens=False)["input_ids"]
                    completion_ids = tokenizer(row["completion"], add_special_tokens=False)["input_ids"]
                    if tokenizer.eos_token_id is not None:
                        completion_ids = completion_ids + [tokenizer.eos_token_id]
                    if not prompt_ids or not completion_ids:
                        rejected.append((index, "empty token sequence"))
                        continue
                    if len(prompt_ids) + len(completion_ids) > max_length:
                        rejected.append((index, f"{len(prompt_ids) + len(completion_ids)} tokens > max_length={max_length}"))
                        continue
                    ids = prompt_ids + completion_ids
                    labels = [-100] * len(prompt_ids) + completion_ids
                    self.items.append({"input_ids": ids, "labels": labels})
                self.rejected = rejected

            def __len__(self):
                return len(self.items)

            def __getitem__(self, index):
                return self.items[index]

        return _Dataset()


class CompletionOnlyCollator:
    def __init__(self, pad_token_id: int):
        self.pad_token_id = pad_token_id

    def __call__(self, features):
        import torch
        width = max(len(item["input_ids"]) for item in features)
        width = ((width + 7) // 8) * 8
        input_ids, labels, attention = [], [], []
        for item in features:
            pad = width - len(item["input_ids"])
            input_ids.append(item["input_ids"] + [self.pad_token_id] * pad)
            labels.append(item["labels"] + [-100] * pad)
            attention.append([1] * (width - pad) + [0] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
            "attention_mask": torch.tensor(attention, dtype=torch.long),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Train HEA Fine-C4 with 4-bit NF4 QLoRA on one CUDA GPU.")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-id", default="meta-llama/Llama-3.1-8B")
    parser.add_argument("--revision", default="main")
    parser.add_argument("--max-seq-length", type=int, default=1024)
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--allow-non-t4", action="store_true")
    args = parser.parse_args()

    if os.environ.get("HEA_LLAMA_LICENSE_USE_AUTHORIZED_BY_ELIGIBLE_LICENSEE") != "1":
        raise SystemExit("STOP: An eligible licensee must first determine that this project use is permitted and handle any required acceptance. This environment flag is only an acknowledgement, not license acceptance or an eligibility bypass.")
    if args.max_seq_length < 256 or args.max_seq_length > 4096:
        raise SystemExit("max-seq-length must be between 256 and 4096 for this initial Colab profile")

    import torch
    import transformers
    import peft
    import bitsandbytes
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    if not torch.cuda.is_available():
        raise SystemExit("CUDA GPU unavailable. Select a Colab GPU runtime before training.")
    gpu_name = torch.cuda.get_device_name(torch.cuda.current_device())
    if "T4" not in gpu_name and not args.allow_non_t4:
        raise SystemExit(f"Expected NVIDIA T4; detected {gpu_name!r}. Use --allow-non-t4 only after reviewing memory settings.")
    if torch.cuda.get_device_properties(0).total_memory < 14 * 1024**3:
        raise SystemExit("GPU has less than 14 GiB VRAM; refusing the T4 profile.")

    train_rows = read_jsonl(args.data_dir / "train.jsonl")
    validation_path = args.data_dir / "validation.jsonl"
    validation_rows = read_jsonl(validation_path) if validation_path.exists() else []
    if not train_rows:
        raise SystemExit("Training split is empty.")
    if not validation_rows:
        raise SystemExit("Validation split is empty; do not train without a held-out validation set.")
    manifest_path = args.data_dir / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit("Dataset manifest.json is missing.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for split_name in ("train.jsonl", "validation.jsonl"):
        expected = manifest.get("files_sha256", {}).get(split_name)
        actual = sha256_file(args.data_dir / split_name)
        if not expected or expected != actual:
            raise SystemExit(f"Dataset integrity check failed for {split_name}.")

    hf_token = os.environ.get("HF_TOKEN")
    from huggingface_hub import HfApi
    model_info = HfApi(token=hf_token).model_info(args.model_id, revision=args.revision)
    resolved_revision = model_info.sha
    if not isinstance(resolved_revision, str) or not re.fullmatch(r"[a-fA-F0-9]{40,64}", resolved_revision):
        raise SystemExit("Could not resolve the base model to an immutable commit hash.")
    tokenizer = AutoTokenizer.from_pretrained(args.model_id, revision=resolved_revision, token=hf_token)
    if tokenizer.eos_token_id is None:
        raise SystemExit("Tokenizer has no EOS token; refusing to build completion labels.")
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    train_dataset = DecisionDataset(train_rows, tokenizer, args.max_seq_length)
    eval_dataset = DecisionDataset(validation_rows, tokenizer, args.max_seq_length)
    if train_dataset.rejected or eval_dataset.rejected:
        rejected = train_dataset.rejected[:8] + eval_dataset.rejected[:8]
        raise SystemExit("Some examples exceed the context window. Nothing was silently truncated. Shorten/re-split them or run a measured larger context. First rejected rows: " + repr(rejected))
    if len(eval_dataset) == 0:
        raise SystemExit("No validation examples fit the configured context length.")

    quant_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.model_id,
        revision=resolved_revision,
        token=hf_token,
        quantization_config=quant_config,
        torch_dtype=torch.float16,
        device_map={"": torch.cuda.current_device()},
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    params = inspect.signature(TrainingArguments.__init__).parameters
    training_kwargs = dict(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=args.learning_rate,
        warmup_ratio=0.03,
        lr_scheduler_type="cosine",
        logging_steps=5,
        save_strategy="epoch",
        save_total_limit=2,
        fp16=True,
        bf16=False,
        optim="paged_adamw_8bit",
        max_grad_norm=0.3,
        gradient_checkpointing=True,
        dataloader_pin_memory=True,
        remove_unused_columns=False,
        report_to="none",
        seed=20261228,
    )
    eval_key = "eval_strategy" if "eval_strategy" in params else "evaluation_strategy"
    training_kwargs[eval_key] = "epoch"
    if "gradient_checkpointing_kwargs" in params:
        training_kwargs["gradient_checkpointing_kwargs"] = {"use_reentrant": False}
    training_args = TrainingArguments(**training_kwargs)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    torch.cuda.reset_peak_memory_stats()
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=CompletionOnlyCollator(tokenizer.pad_token_id),
    )
    train_result = trainer.train()
    eval_metrics = trainer.evaluate()
    trainer.save_model(str(args.output_dir))
    tokenizer.save_pretrained(args.output_dir)
    trainer.save_state()

    base_commit = getattr(model.config, "_commit_hash", None) or resolved_revision
    metadata = {
        "stage": "Fine-C4-FC4-04",
        "base_model_id": args.model_id,
        "base_model_revision_requested": args.revision,
        "base_model_revision_resolved": base_commit,
        "quantization": {"bits": 4, "type": "nf4", "double_quant": True, "compute_dtype": "float16"},
        "lora": {"r": 16, "alpha": 32, "dropout": 0.05, "target_modules": lora_config.target_modules},
        "gpu_name": gpu_name,
        "gpu_total_vram_bytes": torch.cuda.get_device_properties(0).total_memory,
        "gpu_peak_reserved_bytes": torch.cuda.max_memory_reserved(),
        "max_seq_length": args.max_seq_length,
        "software": {
            "python": sys.version,
            "torch": torch.__version__,
            "cuda_runtime": torch.version.cuda,
            "transformers": transformers.__version__,
            "peft": peft.__version__,
            "bitsandbytes": bitsandbytes.__version__,
        },
        "train_examples": len(train_dataset),
        "validation_examples": len(eval_dataset),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "training_metrics": train_result.metrics,
        "evaluation_metrics": eval_metrics,
        "training_log": trainer.state.log_history,
        "note": "Adapter training only. No merged model, GGUF, or autonomous action execution is produced by this script.",
    }
    (args.output_dir / "hea-fc4-training-metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"adapter_dir": str(args.output_dir), "gpu": gpu_name, "train_examples": len(train_dataset), "eval_examples": len(eval_dataset), "peak_vram_gib": round(metadata["gpu_peak_reserved_bytes"] / 1024**3, 2), "eval_metrics": eval_metrics}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
