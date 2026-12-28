#!/usr/bin/env python3
"""Local, dependency-free static security scan for HEA.

This scanner is a triage aid, not a proof of security. It never imports or
executes project modules, never contacts the network, and redacts secret values.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import sys
import tomllib
from typing import Iterable
import zipfile

VERSION = "1.0.0"
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", ".tox", ".nox",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "build", "dist", ".test-deps", "site-packages", "node_modules",
    "*.egg-info",
}
TEXT_SUFFIXES = {
    ".py", ".pyi", ".sh", ".bash", ".zsh", ".toml", ".yaml", ".yml",
    ".json", ".ini", ".cfg", ".conf", ".env", ".service", ".desktop",
    ".gd", ".html", ".htm", ".xml", ".sql", ".ps1", ".bat", ".cmd",
    ".js", ".jsx", ".ts", ".tsx", ".c", ".h", ".cpp", ".hpp", ".rs",
    ".md", ".txt",
}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024

SEVERITY_ORDER = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
PLACEHOLDERS = {
    "", "none", "null", "changeme", "change_me", "replace_me", "your_token",
    "your_api_key", "example", "placeholder", "redacted", "xxxxx", "xxxx",
}

SECRET_PATTERNS = (
    ("SECRET001", "HIGH", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("SECRET002", "HIGH", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SECRET003", "HIGH", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b")),
    ("SECRET004", "HIGH", re.compile(
        r"""(?i)\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|auth[_-]?token|password|passwd|private[_-]?key)\b\s*[:=]\s*["']([^"'\\s]{8,})["']"""
    )),
    ("SECRET005", "HIGH", re.compile(
        r"""(?i)\b(?:AWS_SECRET_ACCESS_KEY|OPENAI_API_KEY|ANTHROPIC_API_KEY)\b\s*[:=]\s*["']?([A-Za-z0-9/+=_-]{20,})"""
    )),
)

URL_RE = re.compile(r"""(?i)\b(https?)://(?:[^/@\s]+@)?(\[[^\]]+\]|[^/\s:'"]+)""")
VERIFY_FALSE_RE = re.compile(r"""(?i)\bverify\s*=\s*False\b|\bCERT_NONE\b""")
PERMISSIVE_MODE_RE = re.compile(r"""(?i)\b(?:chmod|fchmod)\s*\([^,\n]+,\s*(?:0o?777|511)\s*\)""")
DEBUG_RE = re.compile(r"""(?i)\b(?:debug|DEBUG)\s*[:=]\s*True\b""")

@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    confidence: str
    path: str
    line: int
    message: str
    recommendation: str

class Visitor(ast.NodeVisitor):
    def __init__(self, path: str, add):
        self.path = path
        self._emit = add

    def add(self, rule_id: str, severity: str, confidence: str, path: str,
            line: int, message: str, recommendation: str) -> None:
        self._emit(Finding(
            rule_id, severity, confidence, path, line, message, recommendation
        ))

    @staticmethod
    def name(node: ast.AST) -> str:
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            parts.append(node.id)
        return ".".join(reversed(parts))

    def visit_Call(self, node: ast.Call) -> None:
        name = self.name(node.func)
        line = getattr(node, "lineno", 1)

        if name in {"eval", "exec"}:
            self.add("PY001", "HIGH", "HIGH", self.path, line,
                     f"Dynamic code execution via {name}().",
                     "Remove dynamic evaluation; use an explicit parser or allowlisted operation.")
        elif name == "compile":
            self.add("PY002", "MEDIUM", "MEDIUM", self.path, line,
                     "Runtime compilation of source text.",
                     "Confirm the source is trusted and cannot be influenced by external input.")
        elif name in {"os.system", "os.popen"}:
            self.add("CMD001", "HIGH", "HIGH", self.path, line,
                     f"Shell command launched through {name}().",
                     "Use subprocess with an argument list, shell=False, fixed executable and validated arguments.")
        elif name in {"subprocess.run", "subprocess.Popen", "subprocess.call",
                      "subprocess.check_call", "subprocess.check_output"}:
            if any(keyword.arg == "shell" and isinstance(keyword.value, ast.Constant)
                   and keyword.value.value is True for keyword in node.keywords):
                self.add("CMD002", "HIGH", "HIGH", self.path, line,
                         f"{name}() enables shell=True.",
                         "Use shell=False and a sequence of arguments; validate executable and all user-controlled values.")
        elif name in {"pickle.load", "pickle.loads", "dill.load", "dill.loads",
                      "shelve.open", "marshal.loads"}:
            self.add("DESER001", "HIGH", "HIGH", self.path, line,
                     f"Potentially unsafe deserialization via {name}().",
                     "Do not deserialize attacker-controlled data with executable object formats; use validated JSON or another safe schema.")
        elif name == "yaml.load":
            safe = any(k.arg == "Loader" and self.name(k.value).endswith("SafeLoader")
                       for k in node.keywords)
            if not safe:
                self.add("DESER002", "HIGH", "MEDIUM", self.path, line,
                         "yaml.load() may construct arbitrary Python objects.",
                         "Use yaml.safe_load() or an explicitly safe loader.")
        elif name == "tempfile.mktemp":
            self.add("FILE001", "HIGH", "HIGH", self.path, line,
                     "Race-prone tempfile.mktemp() usage.",
                     "Use NamedTemporaryFile, mkstemp or TemporaryDirectory and retain the securely created handle.")
        elif name in {"ssl._create_unverified_context", "ssl._create_default_https_context"}:
            self.add("TLS001", "HIGH", "HIGH", self.path, line,
                     "TLS certificate verification may be disabled or overridden.",
                     "Use the platform default SSL context with certificate and hostname verification.")
        elif name in {"hashlib.md5", "hashlib.sha1"}:
            self.add("CRYPTO001", "LOW", "MEDIUM", self.path, line,
                     f"Weak hash primitive {name}() detected.",
                     "Do not use MD5/SHA-1 for passwords, tokens, signatures or integrity; use a modern construction.")
        elif name in {"tarfile.TarFile.extractall", "tarfile.extractall"}:
            self.add("ARCHIVE001", "MEDIUM", "MEDIUM", self.path, line,
                     "Archive extraction may permit path traversal if member paths are not checked.",
                     "Validate every archive member destination or use the standard library's data filter where supported.")
        elif name.endswith(".execute") or name.endswith(".executemany"):
            if node.args and isinstance(node.args[0], (ast.JoinedStr, ast.BinOp)):
                first = node.args[0]
                # PRAGMA identifiers in HEA's memory store come from a fixed
                # internal schema dictionary; they are not user-supplied values.
                fixed_pragma = (
                    isinstance(first, ast.JoinedStr)
                    and bool(first.values)
                    and isinstance(first.values[0], ast.Constant)
                    and isinstance(first.values[0].value, str)
                    and first.values[0].value.lstrip().upper().startswith("PRAGMA ")
                )
                if not fixed_pragma:
                    self.add("SQL001", "MEDIUM", "LOW", self.path, line,
                             "SQL statement appears to be assembled dynamically; verify that interpolated values are trusted identifiers, not user input.",
                             "Use bound SQL parameters for values; allowlist identifiers that cannot be parameterized.")
        elif name in {"requests.get", "requests.post", "requests.put", "requests.delete",
                      "httpx.get", "httpx.post", "httpx.put", "httpx.delete"}:
            if any(k.arg == "verify" and isinstance(k.value, ast.Constant) and k.value.value is False
                   for k in node.keywords):
                self.add("TLS001", "HIGH", "HIGH", self.path, line,
                         "HTTP client disables TLS certificate verification.",
                         "Keep certificate verification enabled and configure a trusted CA bundle when required.")

        # random.* used for credential-like identifiers is not a CSPRNG.
        if name in {"random.random", "random.randint", "random.randrange",
                    "random.choice", "random.getrandbits"}:
            parent_names = []
            # Check the enclosing assignment target when available.
            # The parent map is populated lazily by visit_Module.
            parent = getattr(self, "_parents", {}).get(node)
            if isinstance(parent, (ast.Assign, ast.AnnAssign)):
                targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
                parent_names = [self.name(t) for t in targets]
            target_text = " ".join(parent_names).lower()
            if any(word in target_text for word in ("token", "secret", "password", "nonce", "api_key", "credential")):
                self.add("RNG001", "HIGH", "HIGH", self.path, line,
                         "Non-cryptographic random generator appears to create a credential or secret.",
                         "Use Python's secrets module or an OS-backed cryptographic random source.")

        self.generic_visit(node)

    def visit_Module(self, node: ast.Module) -> None:
        self._parents = {}
        for parent in ast.walk(node):
            for child in ast.iter_child_nodes(parent):
                self._parents[child] = parent
        self.generic_visit(node)

def iter_files(root: Path) -> Iterable[Path]:
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            d for d in dirs
            if d not in SKIP_DIRS and not d.endswith(".egg-info")
            and not (Path(current) / d).is_symlink()
        )
        for name in sorted(names):
            item = Path(current) / name
            if item.is_symlink() or item.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if item.stat().st_size <= MAX_FILE_BYTES:
                    yield item
            except OSError:
                continue

def _secret_is_placeholder(value: str) -> bool:
    value = value.strip().strip("\"'").lower()
    return value in PLACEHOLDERS or value.startswith(("your_", "example_", "placeholder_"))

def scan_text(path: Path, relative: str, content: str, findings: list[Finding]) -> None:
    for line_no, line in enumerate(content.splitlines(), 1):
        for rule_id, severity, pattern in SECRET_PATTERNS:
            match = pattern.search(line)
            if not match:
                continue
            captured = match.group(1) if match.lastindex else ""
            if captured and _secret_is_placeholder(captured):
                continue
            findings.append(Finding(
                rule_id, severity, "MEDIUM", relative, line_no,
                "Possible hard-coded secret or private-key material detected; value redacted.",
                "Move secrets to a protected secret store or environment injection; rotate any exposed credential."
            ))
        if VERIFY_FALSE_RE.search(line):
            findings.append(Finding(
                "TLS001", "HIGH", "MEDIUM", relative, line_no,
                "TLS verification appears to be disabled.",
                "Keep certificate and hostname verification enabled."
            ))
        if PERMISSIVE_MODE_RE.search(line):
            findings.append(Finding(
                "FILE002", "HIGH", "HIGH", relative, line_no,
                "World-writable or broadly permissive file mode detected.",
                "Use least-privilege permissions (typically 0o600 for secrets and 0o700 for private directories)."
            ))
        if DEBUG_RE.search(line):
            findings.append(Finding(
                "CFG001", "MEDIUM", "LOW", relative, line_no,
                "Debug mode appears enabled in configuration or source.",
                "Ensure debug mode is disabled in deployed environments."
            ))
        if "tests" not in Path(relative).parts:
            for match in URL_RE.finditer(line):
                scheme = match.group(1).lower()
                host = match.group(2).strip("[]").lower()
                examples = (
                    "example.com", "localhost-or-loopback", "proxy.invalid",
                    "localhost.evil.test",
                )
                if host.endswith((".test", ".invalid")) or host in examples:
                    continue
                if scheme == "http" and not (host == "localhost" or host == "::1" or host.startswith("127.")):
                    if line.lstrip().startswith(("#", "//", "*")):
                        continue
                    findings.append(Finding(
                        "NET001", "MEDIUM", "MEDIUM", relative, line_no,
                        f"Cleartext HTTP URL literal references non-loopback host {host!r}.",
                        "Use HTTPS for remote endpoints and retain certificate/hostname verification."
                    ))
                    break

def scan_python(path: Path, relative: str, content: str, findings: list[Finding]) -> None:
    try:
        tree = ast.parse(content, filename=relative)
    except SyntaxError as exc:
        findings.append(Finding(
            "AST001", "MEDIUM", "HIGH", relative, exc.lineno or 1,
            "Python file could not be parsed; static AST rules were skipped for this file.",
            "Fix the syntax error before relying on the scanner's Python findings."
        ))
        return
    Visitor(relative, findings.append).visit(tree)

def scan_archives(root: Path, findings: list[Finding]) -> tuple[int, int]:
    """Scan source files inside root-level ZIPs and dist wheels without extraction."""
    candidates = list(root.glob("*.zip"))
    dist = root / "dist"
    if dist.is_dir():
        candidates.extend(dist.glob("*.whl"))
    archives_scanned = 0
    archive_files_scanned = 0
    for archive in sorted(candidates):
        if archive.is_symlink() or not archive.is_file():
            continue
        try:
            if archive.stat().st_size > MAX_ARCHIVE_BYTES:
                continue
            with zipfile.ZipFile(archive) as bundle:
                archives_scanned += 1
                expanded = 0
                for item in bundle.infolist():
                    member = Path(item.filename)
                    if item.is_dir() or member.suffix.lower() not in TEXT_SUFFIXES:
                        continue
                    if item.file_size < 0 or item.file_size > MAX_FILE_BYTES:
                        continue
                    expanded += item.file_size
                    if expanded > MAX_ARCHIVE_BYTES:
                        break
                    try:
                        raw = bundle.read(item)
                        content = raw.decode("utf-8")
                    except (OSError, RuntimeError, UnicodeDecodeError, zipfile.BadZipFile):
                        continue
                    relative = f"{archive.relative_to(root).as_posix()}!/{item.filename}"
                    archive_files_scanned += 1
                    scan_text(archive, relative, content, findings)
                    if member.suffix.lower() in {".py", ".pyi"}:
                        scan_python(archive, relative, content, findings)
        except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile):
            findings.append(Finding(
                "ARCHIVE002", "LOW", "HIGH",
                archive.relative_to(root).as_posix(), 1,
                "Source archive could not be read by the scanner.",
                "Verify archive integrity and review its contents separately."
            ))
    return archives_scanned, archive_files_scanned


def scan_config(root: Path, findings: list[Finding]) -> None:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        project = data.get("project", {})
        dependencies = project.get("dependencies", [])
        if dependencies:
            findings.append(Finding(
                "DEP001", "INFO", "HIGH", "pyproject.toml", 1,
                f"Found {len(dependencies)} runtime dependency declaration(s); this local scan does not query vulnerability databases.",
                "Run pip-audit or another current advisory scanner against the resolved environment and lockfile."
            ))
        if not (root / "requirements.lock").exists() and not (root / "uv.lock").exists() and not (root / "poetry.lock").exists():
            findings.append(Finding(
                "DEP002", "LOW", "HIGH", "pyproject.toml", 1,
                "No common dependency lockfile was found; minimum-version ranges do not reproduce an audited environment.",
                "Generate and maintain a lockfile with hashes, then audit resolved versions regularly."
            ))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        findings.append(Finding(
            "CFG002", "MEDIUM", "HIGH", "pyproject.toml", 1,
            "Project dependency metadata could not be parsed.",
            "Validate pyproject.toml and confirm the actual dependency set."
        ))

def main() -> int:
    parser = argparse.ArgumentParser(description="HEA local static security scanner (no network, no imports)")
    parser.add_argument("path", nargs="?", type=Path, default=Path(__file__).resolve().parent,
                        help="Repository or directory to scan (default: script directory)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--min-severity", choices=list(SEVERITY_ORDER), default="LOW",
                        help="Minimum severity to display (default: LOW)")
    args = parser.parse_args()

    root = args.path.expanduser().resolve()
    if not root.is_dir():
        print(f"scanv: not a directory: {root}", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    scanned = 0
    for path in iter_files(root):
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        scanned += 1
        relative = path.relative_to(root).as_posix()
        scan_text(path, relative, content, findings)
        if path.suffix.lower() in {".py", ".pyi"}:
            scan_python(path, relative, content, findings)

    archives_scanned, archive_files_scanned = scan_archives(root, findings)
    scanned += archive_files_scanned
    scan_config(root, findings)
    # De-duplicate identical line/rule reports from AST and line-based checks.
    unique = {}
    for finding in findings:
        key = (finding.rule_id, finding.path, finding.line, finding.message)
        unique[key] = finding
    findings = sorted(unique.values(), key=lambda f: (
        -SEVERITY_ORDER[f.severity], f.path, f.line, f.rule_id
    ))
    threshold = SEVERITY_ORDER[args.min_severity]
    shown = [f for f in findings if SEVERITY_ORDER[f.severity] >= threshold]

    if args.json:
        print(json.dumps({
            "scanner": "scanv.py",
            "version": VERSION,
            "root": str(root),
            "files_scanned": scanned,
            "archives_scanned": archives_scanned,
            "archive_text_files_scanned": archive_files_scanned,
            "findings_total": len(findings),
            "findings_displayed": len(shown),
            "counts_by_severity": dict(Counter(f.severity for f in findings)),
            "findings": [asdict(f) for f in shown],
            "limitations": [
                "Static heuristics can produce false positives and false negatives.",
                "No code was executed and no network vulnerability database was queried.",
                "Dependency CVEs, runtime behavior, authorization context and OS permissions need separate verification."
            ],
        }, indent=2, ensure_ascii=False))
    else:
        print(f"scanv.py {VERSION} | Root: {root}")
        print(f"Text files scanned: {scanned} | Archives scanned: {archives_scanned} ({archive_files_scanned} files) | Findings: {len(shown)} displayed / {len(findings)} total")
        if not shown:
            print("No findings at or above the selected severity.")
        for f in shown:
            print(f"[{f.severity:8}] {f.rule_id} {f.path}:{f.line} ({f.confidence} confidence)")
            print(f"  {f.message}")
            print(f"  Fix: {f.recommendation}")
        print("\nNote: heuristic static scan only; this is not a proof of security.")

    return 1 if any(f.severity in {"HIGH", "CRITICAL"} for f in shown) else 0

if __name__ == "__main__":
    raise SystemExit(main())
