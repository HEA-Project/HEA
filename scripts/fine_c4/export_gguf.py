from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export HEA's trained LoRA adapter beside a Q4_K_M GGUF base model.")
    parser.add_argument("--llama-cpp-dir", type=Path, required=True)
    parser.add_argument("--base-model-dir", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--keep-f16-base", action="store_true")
    args = parser.parse_args()

    convert_base = args.llama_cpp_dir / "convert_hf_to_gguf.py"
    convert_lora = args.llama_cpp_dir / "convert_lora_to_gguf.py"
    quantize = args.llama_cpp_dir / "build/bin/llama-quantize"
    for path in (convert_base, convert_lora, quantize, args.base_model_dir / "config.json", args.adapter_dir / "adapter_config.json", args.adapter_dir / "adapter_model.safetensors"):
        if not path.exists():
            raise SystemExit(f"Required file not found: {path}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    base_f16 = args.output_dir / "hea-qwen3-8b-base-f16.gguf"
    base_q4 = args.output_dir / "hea-qwen3-8b-base-Q4_K_M.gguf"
    adapter_gguf = args.output_dir / "hea-fc4-lora-f16.gguf"

    run([sys.executable, str(convert_base), str(args.base_model_dir), "--outfile", str(base_f16), "--outtype", "f16"])
    run([str(quantize), str(base_f16), str(base_q4), "Q4_K_M"])
    run([sys.executable, str(convert_lora), str(args.adapter_dir), "--base", str(args.base_model_dir), "--outfile", str(adapter_gguf), "--outtype", "f16"])

    if not base_q4.is_file() or not adapter_gguf.is_file() or base_q4.stat().st_size == 0 or adapter_gguf.stat().st_size == 0:
        raise SystemExit("Export verification failed: expected non-empty Q4_K_M base and LoRA GGUF files.")
    if not args.keep_f16_base:
        base_f16.unlink(missing_ok=True)

    metadata_path = args.adapter_dir / "hea-fc4-training-metadata.json"
    training_metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    manifest = {
        "stage": "Fine-C4-FC4-05",
        "base_model_id": training_metadata.get("base_model_id", "Qwen/Qwen3-8B-Base"),
        "base_model_revision_resolved": training_metadata.get("base_model_revision_resolved"),
        "quantized_base": {"file": base_q4.name, "quantization": "Q4_K_M", "bytes": base_q4.stat().st_size, "sha256": sha256_file(base_q4)},
        "adapter": {"file": adapter_gguf.name, "format": "GGUF-LoRA-F16", "bytes": adapter_gguf.stat().st_size, "sha256": sha256_file(adapter_gguf)},
        "training_metadata_sha256": sha256_file(metadata_path) if metadata_path.exists() else None,
        "inference_pair_required": True,
        "note": "The fine-tuned model is the Q4_K_M base plus this LoRA adapter. They are not a single merged GGUF file.",
    }
    (args.output_dir / "hea-fc4-export-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
