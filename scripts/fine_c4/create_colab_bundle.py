from __future__ import annotations

import argparse
import fnmatch
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {
    ".git", ".venv", ".venv-fc4", ".test-deps", ".test-deps-fc4",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".cache", "node_modules", "dist", "build", "packages",
}
SKIP_FILE_PATTERNS = (
    ".env", ".env.*", "*.gguf", "*.safetensors", "*.ckpt", "*.pt", "*.pth",
    "*.key", "*.pem", "*.p12", "*.pfx", "credentials.json", "token.json",
    ".DS_Store", "FC4-03-Teachers-T4.ipynb", "FC4-03-Teachers-T4-v*.ipynb",
)


def excluded(relative: Path) -> bool:
    if any(part in SKIP_DIRS for part in relative.parts[:-1]):
        return True
    name = relative.name
    if name in SKIP_DIRS:
        return True
    return any(fnmatch.fnmatch(name, pattern) for pattern in SKIP_FILE_PATTERNS)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a clean, upload-ready HEA source ZIP for the Fine-C4 Colab notebooks."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path.home() / "HEA-Colab-FC4-03.zip",
        help="Output ZIP path (default: ~/HEA-Colab-FC4-03.zip).",
    )
    args = parser.parse_args()

    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise SystemExit(f"Refusing to overwrite existing bundle: {output}")

    included = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(ROOT.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            if excluded(relative):
                continue
            archive.write(path, Path("HEA") / relative)
            included += 1

    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"Created: {output}")
    print(f"Files: {included}")
    print(f"Bytes: {output.stat().st_size}")
    print(f"SHA-256: {digest}")
    print("Excluded: Git metadata, virtual environments, caches, the separately uploaded FC4-03 notebook, model weights and common secrets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
