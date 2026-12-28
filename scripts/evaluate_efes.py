#!/usr/bin/env python3
"""Run the deterministic EFES P9 synthetic evaluation matrix.

This evaluates software invariants and configured model behavior only. It is
not a psychological study and does not measure human affect or consciousness.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
RELEASE_VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
DEFAULT_OUTPUT = ROOT / "logs" / f"efes-evaluation-v{RELEASE_VERSION}.json"


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scenarios: list[dict[str, str]] = []

    def addSuccess(self, test):
        self.scenarios.append({"id": test.id(), "status": "passed"})
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.scenarios.append({"id": test.id(), "status": "failed"})
        super().addFailure(test, err)

    def addError(self, test, err):
        self.scenarios.append({"id": test.id(), "status": "error"})
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.scenarios.append({"id": test.id(), "status": "skipped"})
        super().addSkip(test, reason)

    def addExpectedFailure(self, test, err):
        self.scenarios.append({"id": test.id(), "status": "expected_failure"})
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self.scenarios.append({"id": test.id(), "status": "unexpected_success"})
        super().addUnexpectedSuccess(test)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"JSON report path (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT / "src"))
    tests_dir = ROOT / "tests"
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test_efes_evaluation.py",
        top_level_dir=str(tests_dir),
    )

    started = time.perf_counter()
    runner = unittest.TextTestRunner(
        stream=sys.stdout,
        verbosity=2,
        resultclass=RecordingResult,
    )
    result = runner.run(suite)
    elapsed = time.perf_counter() - started

    report = {
        "report_schema": "hea.efes.synthetic-evaluation.v1",
        "release": RELEASE_VERSION,
        "phase": "P9",
        "evaluation": "EFES deterministic synthetic regression matrix",
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "status": "passed" if result.wasSuccessful() else "failed",
        "duration_seconds": round(elapsed, 6),
        "summary": {
            "total": result.testsRun,
            "passed": len(result.successes) if hasattr(result, "successes") else sum(
                item["status"] == "passed" for item in result.scenarios
            ),
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
            "expected_failures": len(result.expectedFailures),
            "unexpected_successes": len(result.unexpectedSuccesses),
        },
        "scenarios": result.scenarios,
        "scope": [
            "deterministic behavior for fixed synthetic inputs",
            "UNKNOWN propagation without fabricated neutral values",
            "immutable graph snapshots with concurrent episodes",
            "bounded mood response under monotonic and alternating inputs",
            "single-axis parameter ablation without cross-axis coupling",
            "motivational proposal TTL and review-only semantics",
        ],
        "limitations": [
            "synthetic software tests are not empirical psychological validation",
            "the report does not measure human emotion or subjective experience",
            "configured coefficients remain engineering parameters, not biological constants",
        ],
    }

    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)
    print(f"Evaluation report: {output}")
    print(f"Result: {report['status']} ({report['summary']['passed']}/{report['summary']['total']})")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
