"""Check the installed dependency closure used by the Fine-C4 Colab runtime."""

from __future__ import annotations

import argparse
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def check_dependencies(requirements, distribution=metadata.distribution):
    """Return missing or incompatible requirements, including active dependencies."""
    pending = list(requirements)
    visited = set()
    errors = set()
    while pending:
        requirement = Requirement(pending.pop())
        if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
            continue
        try:
            installed = distribution(requirement.name)
        except metadata.PackageNotFoundError:
            errors.add(f"{requirement}: not installed")
            continue
        if requirement.specifier and not requirement.specifier.contains(
            installed.version, prereleases=True
        ):
            errors.add(f"{requirement}: installed {installed.version}")
        extras = frozenset(requirement.extras)
        key = (canonicalize_name(requirement.name), extras)
        if key in visited:
            continue
        visited.add(key)
        for dependency in installed.requires or ():
            child = Requirement(dependency)
            if child.marker and not any(
                child.marker.evaluate({"extra": extra}) for extra in ("", *extras)
            ):
                continue
            # The parent extra has already been evaluated.
            child.marker = None
            pending.append(str(child))
    return sorted(errors)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    requirements = ["torch", "packaging"]
    for path in args.files:
        for line in path.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                requirements.append(line)
    errors = check_dependencies(requirements)
    if errors:
        print("Fine-C4 dependency conflicts:")
        print("\n".join(errors))
        return 1
    print("Fine-C4 dependency closure: consistent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
