# HEA — Human Emulation Architecture

**Version:** 1.33.1 · **Status:** research and software prototype · **Python:** 3.11+ · **License:** MIT

HEA is a modular local software architecture for functional emulation of selected cognitive and affect-related processes. It combines a deterministic host, local language-model interface, bounded chat, encrypted memory, autonomy decision contracts and the EFES affect-state prototype.

HEA's internal numerical states are computational representations. They are not evidence of consciousness, subjective experience or human emotions.

## What works today

- **Host and runtime:** lifecycle-managed modules, typed events, bounded event delivery and a local runtime facade.
- **Local LLM and chat:** loopback-only llama.cpp HTTP integration, bounded text conversations, explicit memory retrieval and RAM-only session history.
- **EFES affect state:** deterministic appraisal-to-vector mapping, bounded state updates and optional encrypted persistence.
- **EFES chat style adapter (opt-in):** the integrated runtime can translate the current EFES vector into bounded presentation preferences (tone, detail and structure). It is OFF by default and cannot change safety rules, permissions, authorization, available tools or actions.
- **Encrypted memory:** authenticated encryption and Argon2id-derived keys, with explicit retrieval and data-kind boundaries.
- **KPSP:** POSIX CLI worker supervision, heartbeat monitoring and incident reporting; see [docs/KPSP.md](docs/KPSP.md).
- **Fine-C4 tooling:** schema-validated teacher pipeline, resumable Colab candidate generation and training assets. FC4-03 Teacher A uses the disambiguated v0.2.1 prompt with one bounded repair attempt; GPU inference/training remains environment-dependent and is not part of default CI.

## Installation

```bash
git clone https://github.com/HEA-Project/HEA.git
cd HEA
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

The test extra installs Pillow for image-related tests and jsonschema for Fine-C4 schema validation. Runtime dependencies are installed with the project.

For optional desktop capture or vision features:

```bash
python -m pip install -e ".[desktop,vision-image]"
```

## Quick start

Validate configuration:

```bash
hea --check --config config/hea.toml
```

Start a local llama.cpp server at the loopback address configured in `config/hea.toml`, then launch:

```bash
hea-runtime --config config/hea.toml
```

Chat commands: `/clear`, `/efes on`, `/efes off`, `/exit`.

Enable EFES presentation modulation at startup:

```bash
hea-runtime --config config/hea.toml --efes-style
```

The default is OFF. EFES style changes presentation instructions only.

## EFES demonstration

```bash
hea-efes-demo
```

The deterministic demonstration prints a synthetic event, appraisal, affect state, derived style, model instruction and response preview. It uses synthetic objective inputs and a template preview: it does **not** call an LLM or infer a person's emotional state.

## Tests and continuous integration

```bash
python -m compileall -q src tests
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions runs compilation and the complete unittest suite on pushes to `master`, pull requests targeting `master`, and manual dispatch. It installs the declared `.[test]` dependencies, including `jsonschema`.

## Project maturity

| Maturity | Meaning |
|---|---|
| Implemented | Defined API and automated tests; scope documented. |
| Integrated | Used by a real runtime path or end-to-end demonstration. |
| Experimental | Optional or research-stage; not part of the default runtime path. |
| Planned | Design or documentation only; not implemented. |

See [docs/EFES-MATURITY.md](docs/EFES-MATURITY.md) for the subsystem inventory and [CHANGELOG.md](CHANGELOG.md) for release history.

## Important limitations

- HEA is a prototype, not a validated model of human cognition or emotion.
- EFES appraisal coefficients are engineering defaults, not empirically validated psychological constants.
- EFES chat modulation is presentation-only, opt-in and dependent on a state supplied by the runtime.
- The demo uses synthetic input and a deterministic response preview, not model inference.
- Chat history is held in RAM and is not automatically persisted. Memory retrieval is separately opt-in.
- The local LLM endpoint is restricted to loopback HTTP. Model quality, latency and hardware requirements depend on the selected local model.
- Vision, desktop capture, avatar, speech, advanced EFES pipelines and autonomy pathways have feature-specific limits and are not all enabled by default.
- KPSP cannot protect against host OS failure, power loss, hardware faults, supervisor termination or system-level out-of-memory conditions.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Runtime](docs/RUNTIME.md) · [Chat](docs/CHAT.md) · [EFES](docs/EFES.md) · [EFES maturity](docs/EFES-MATURITY.md) · [Security](docs/SECURITY.md) · [KPSP](docs/KPSP.md) · [LM](docs/LM.md) · [LRMM](docs/LRMM.md)

## Contributing

Changes should include focused tests, preserve explicit security boundaries, and document whether a component is implemented, integrated, experimental or planned. Avoid adding EFES layers until existing runtime paths and demonstrations are exercised and maintained.
