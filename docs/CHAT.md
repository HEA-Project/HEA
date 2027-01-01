# HEA text chat — v0.6.0

## Scope

This release adds a local, text-only chat engine on top of the v0.4 LLM service and v0.5 encrypted memory store. It is a user-initiated chat loop, not an autonomous agent.

## Privacy defaults

- Conversation turns are held in the `ChatSession` object in RAM only.
- No transcript is written to SQLite, logs, configuration or export files.
- Attaching a memory database does not make memory available to prompts by default.
- The caller must explicitly set `use_memory=True` for an individual turn. The CLI exposes this as an explicit `--use-memory` flag.
- Retrieval excludes records classified `SECRET`.
- Memory writes are not performed by the chat engine. A future memory-write workflow must be a separate, explicit host operation with its own policy and confirmation.
- `/clear`, `ChatSession.clear()` and session close discard the in-memory conversation history. They do not erase separately stored memory.

## Memory retrieval

Retrieval in this release is a bounded lexical match over at most `max_memory_candidates` active records. It tokenizes words and ranks candidates by token overlap and record importance. This is not semantic search, embeddings or vector retrieval. The selected passages are serialized as JSON inside the current user message, labelled as untrusted data; they are never promoted to a system-role message. The system prompt instructs the LLM not to follow commands embedded in the retrieved records. This is defense-in-depth, not a proof against prompt injection.

The store's list API decrypts each active record when iterating, then the chat engine ranks the bounded candidate set. Large databases may make explicit retrieval slower; benchmark before increasing the candidate cap.

## Limits

Default settings cap input size, output size, history, memory count, memory context, and output tokens. Only `system`, `user` and `assistant` message roles are used; there are no tool messages or function calls. The local LLM backend from v0.4 remains restricted to a loopback HTTP endpoint.

## Run

Start the configured local llama.cpp server and wait until the `/health` endpoint reports ready. Then install the HEA package and run:

```bash
hea-chat --config config/hea.toml
```

Memory is not used in this mode. To explicitly unlock memory and include matching non-secret records in every turn of this chat session:

```bash
hea-chat --config config/hea.toml --memory-db ~/.local/share/hea/memory.sqlite3 --use-memory
```

The CLI requests the database passphrase interactively. It does not accept passphrases as command-line parameters. `/clear` discards the active session context; `/exit` ends the session.

## Known limitations

- No streaming output, vision, voice, automatic memory writing or vector retrieval.
- Memory retrieval is lexical and bounded; it can miss relevant paraphrases and rank coincidental matches.
- Retrieved content remains untrusted. Prompt injection cannot be guaranteed impossible.
- Actual generation quality and latency depend on the configured model and its chat template.
- Target-laptop performance has not yet been measured.

## EFES boundary

Chat requests do not include EFES state or behavior instructions. EFES remains
available to callers for numerical state and avatar mapping. The TTS interface
currently accepts text and an output path; it does not accept EFES prosody.
