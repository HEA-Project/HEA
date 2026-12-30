import sys
import unittest
from importlib import metadata
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/fine_c4"))
from check_dependencies import check_dependencies


class FineC4DependencyTests(unittest.TestCase):
    def distribution(self, packages):
        def lookup(name):
            if name not in packages:
                raise metadata.PackageNotFoundError(name)
            version, requires = packages[name]
            return SimpleNamespace(version=version, requires=requires)
        return lookup

    def test_checks_transitive_requirements(self):
        lookup = self.distribution({
            "teacher": ("1.0", ["tokenizer>=2"]),
            "tokenizer": ("1.0", []),
        })
        self.assertEqual(check_dependencies(["teacher"], lookup), [
            "tokenizer>=2: installed 1.0"
        ])

    def test_only_checks_requested_extras_and_active_markers(self):
        lookup = self.distribution({
            "teacher": ("1.0", ['optional; extra == "gpu"', 'unused; python_version < "2"']),
        })
        self.assertEqual(check_dependencies(["teacher"], lookup), [])
        self.assertEqual(check_dependencies(["teacher[gpu]"], lookup), ["optional: not installed"])

    def test_checks_constraints_even_when_already_visited(self):
        lookup = self.distribution({"teacher": ("1.0", ["teacher>=2"])})
        self.assertEqual(check_dependencies(["teacher"], lookup), [
            "teacher>=2: installed 1.0"
        ])


if __name__ == "__main__":
    unittest.main()
