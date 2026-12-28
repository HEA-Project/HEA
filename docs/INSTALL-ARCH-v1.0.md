# Installation on Arch Linux — HEA v1.0.0

This guide installs the Python package in a virtual environment. It does not install or download an LLM model, llama.cpp server, voice engine, avatar, or system service.

## 1. Extract and create a virtual environment

```bash
unzip HEA-v1.0-Integrated-Runtime.zip
cd HEA-v1.0-Integrated-Runtime
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ./hea-1.0.0-py3-none-any.whl
```

The wheel is supplied as a separate release download. Save it at the path you pass to `pip install` (for example, inside the extracted project folder). `cryptography` and `argon2-cffi` are declared runtime dependencies; pip may need network access to install them if they are not already available.

## 2. Verify the installation

```bash
hea --version
hea-runtime --version
hea-runtime --help
```

Expected version output: `HEA 1.0.0`.

## 3. Configure the local LLM endpoint

Review `config/hea.toml`. The default local endpoint is `http://127.0.0.1:9931`. Start a llama.cpp server separately, binding it only to loopback, and ensure its model and chat template are compatible with the client. HEA does not install model weights or start the llama.cpp server automatically.

Then run:

```bash
hea-runtime --config config/hea.toml
```

## 4. Optional encrypted memory retrieval

Create a database first using `hea-memory init --db PATH`, then start the integrated runtime:

```bash
hea-runtime \
  --config config/hea.toml \
  --memory-db ~/.local/share/hea/memory.sqlite3 \
  --use-memory
```

The database passphrase is entered at a hidden interactive prompt. Do not place it in a command, shell history, environment variable, source file or log. Memory retrieval is disabled unless `--use-memory` is present.

## 5. Scope and limitations

- The runtime is a foreground command-line process; no systemd unit or background daemon is installed.
- No shell, web-writing, messaging, account or external action tools are included.
- Module readiness markers are within one process; they are not an OS sandbox.
- No real model or target-machine performance test is claimed by the source release. Run the model benchmark and review RAM, CPU, temperature and latency on the target laptop before enabling a larger workload.
