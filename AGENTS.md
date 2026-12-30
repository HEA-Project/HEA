# Repository Guidelines

## Project Structure & Module Organization

HEA is a Python 3.11+ package using a `src` layout. Runtime modules live in `src/hea/`, grouped by area such as `core`, `runtime`, `llm`, `memory`, `speech`, and `efes`. Automated tests are in the top-level `tests/` directory and use `unittest`. Supporting material is organized into `docs/` (design and usage), `config/` (example settings), `assets/` (runtime assets), `spec/` (component specifications), `scripts/` (utilities and Fine-C4 tooling), and `notebooks/` (experiments).

## Build, Test, and Development Commands

Create an editable development install with test dependencies:

```bash
python -m pip install -e ".[test]"
```

Compile source and test files, then run the complete suite:

```bash
python -m compileall -q src tests
PYTHONPATH=src python -m unittest discover -s tests -v
```

Validate the sample configuration with `hea --check --config config/hea.toml`. Launch the local runtime with `hea-runtime --config config/hea.toml` after starting the configured loopback llama.cpp server. CI runs compilation and the full unittest suite.

## Coding Style & Naming Conventions

Follow the surrounding Python style: four-space indentation, descriptive `snake_case` functions and variables, `PascalCase` classes, and module names in lowercase. Keep changes focused and preserve the package's typed interfaces and explicit security boundaries. No formatter or linter is configured in `pyproject.toml`; match nearby code and keep imports and formatting consistent with the module.

## Testing Guidelines

Use Python's built-in `unittest` framework. Name test files `test_*.py` and test methods `test_*`; place coverage alongside the relevant subsystem in `tests/`. Add focused tests for behavior changes, including boundary and failure cases when relevant. Run both compile and unittest commands above before submitting; optional integrations or GPU-dependent Fine-C4 work may require environment-specific validation.

## Commit & Pull Request Guidelines

User preference: "Cada que acabes de escribir código haz push y sube la rama master a GitHub (\"git push origin master\")"

Recent history includes both Conventional Commit prefixes (`feat:`, `fix:`) and concise imperative summaries. Use a short, specific imperative subject; a prefix is appropriate when it clarifies the change. Pull requests should explain the behavior and motivation, note relevant tests and any environment limits, link related issues when available, and include documentation updates for changed user-facing behavior or subsystem maturity.

## Security & Configuration

Do not commit secrets, local model files, generated logs, or machine-specific configuration. Keep local LLM access loopback-only and preserve explicit authorization, data-kind, and persistence boundaries. Use the checked-in configuration as an example and document any new settings.
