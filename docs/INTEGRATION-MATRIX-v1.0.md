# HEA v1.0.0 Integration Matrix

| Subsystem | Integrated surface | Optional dependency | Activation | Limitation |
|---|---|---|---|---|
| Core host | Host lifecycle and event bus | None | Runtime start | Single process |
| Event contracts | Four runtime event contracts | None | Registered before start | Metadata-only notifications |
| Module manager | Readiness markers + dependency graph | None | Runtime start | Not OS-level process isolation |
| LLM | `LLMService` / `LLMBackend` | Mock backend or local llama.cpp server | Explicit injection / local factory | No model weights, tools or streaming |
| Text chat | `ChatEngine` + `ChatSession` | LLM backend | New session + send | RAM-only transcript |
| Memory | `EncryptedMemoryStore` | Unlocked encrypted DB | Explicit injection | No implicit DB opening |
| Memory retrieval | `send_text(..., use_memory=True)` | Memory + chat | Per-request opt-in | Lexical retrieval, SECRET excluded |
| EFES | `AffectEngine` | None | Explicit update/decay calls | Numeric emulation only |
| EFES persistence | Encrypted state adapter | Memory | `persist_efes=True` | Numerical snapshots only |
| ACP | `ACPEngine` | Sealed operation registry | Explicit engine + cycle call | Explicit candidates; no daemon |
| Identity | `IdentityEngine` | Encrypted memory | Explicit proposal | Technical claims only; caller supplies evidence |
| Audit | Hash-chain audit log | Configured path | When audit required | Hash chain does not stop privileged replacement |
| Speech / avatar / vision / web | Not integrated | — | — | Deferred |

## Verified integration paths

- Host starts and stops with each optional dependency combination covered by runtime tests.
- Chat runs through an injected deterministic mock; metadata event omits message content.
- Memory is excluded unless the caller explicitly enables retrieval.
- EFES update emits bounded numerical state; persistence is opt-in.
- ACP runs only with a supplied engine and explicitly registered internal operation.
- Identity writes an encrypted claim and emits claim metadata without value/evidence text.
- Health output exposes feature flags and module states, not prompt content, memory records or credentials.

## Not verified in v1.0.0

No real llama.cpp model was started for the integrated test run. No target-laptop hardware benchmark, long-duration thermal test, OS sandbox, process supervisor, automatic consolidation, speech, avatar, vision or web research was performed.
