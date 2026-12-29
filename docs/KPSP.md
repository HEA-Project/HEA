# Kernel Panic Security Protocol (KPSP)

**Protocol ID:** `core.kpsp`  
**Specification version:** 0.2.0  
**Status:** Initial runtime implemented and tested; incident coverage remains partial.  
**Scope:** Fail-stop protection for the HEA application process.

## 1. Purpose

The Kernel Panic Security Protocol (KPSP) defines how HEA should respond when its own runtime reaches a state in which continuing operation is no longer trustworthy. Its intended response is to stop HEA services, block further operations, preserve a small amount of safe diagnostic metadata and show a blue emergency screen explaining that HEA has stopped.

KPSP is an application-level containment mechanism. It is an operational fail-stop protocol, not a cryptographic protocol and not a security certification. The word *kernel* is part of the protocol's name and does not mean that HEA installs or modifies an operating-system kernel component.

KPSP cannot guarantee that the computer itself will never crash. A Python application cannot prevent power loss, hardware faults, an operating-system kernel panic, a driver failure, process termination by the operating system, or an out-of-memory kill that prevents the supervisor from running. KPSP's narrower objective is to prevent HEA from continuing after a critical internal failure and to reduce the chance that such a failure cascades into corrupted application state or unsafe actions.

## 2. Design principles

1. **Fail closed.** Once a critical incident is latched, new HEA work and execution approvals are denied.
2. **Contain HEA, not the computer.** The protocol must never reboot, power off, suspend, reset or otherwise control the host operating system.
3. **Stop once.** Incident handling is idempotent. Repeated notifications must not start competing shutdown sequences or multiple emergency windows.
4. **Preserve evidence without exposing secrets.** Record bounded incident metadata; do not place credentials, memory contents, prompts, screenshots or raw user data on the emergency screen.
5. **Prefer isolation to global shutdown.** A failing optional component should be disabled independently when the remaining runtime can still be trusted.
6. **Keep the emergency path small.** The screen renderer and supervisor must not depend on the LLM, EFES, vision, speech, desktop capture, cursor control or encrypted memory.
7. **Make recovery deliberate.** KPSP does not automatically restart HEA, retry a failed action, or replay pending work.
8. **Be honest about cleanup.** A timeout or failed module stop is reported as incomplete cleanup, never presented as a successful shutdown.

## 3. Current HEA baseline

The current source tree already provides useful lifecycle primitives:

| Existing component | Current behavior relevant to KPSP |
|---|---|
| Host | Has STOPPED, STARTING, RUNNING, STOPPING and FAILED states. |
| HEARuntime | Has CREATED, RUNNING, STOPPED and FAILED states. |
| ModuleManager | Starts modules in dependency order and stops them in reverse order. It records module failures. |
| Host.stop() | Publishes a stopping event when possible, stops modules, closes the execution boundary and closes the event bus. |
| Host.health() | Reports Host, module, execution-boundary and integration health metadata. |
| EncryptedMemoryStore | Authenticates encrypted records and reports integrity/passphrase errors. |
| HashChainAuditLog | Provides tamper-evident audit records when configured. |

These features are not a KPSP implementation. In particular:

- KPSP now provides a separate supervisor process, a private local socketpair IPC channel, a typed incident record and a one-shot incident latch.
- Both supported command entry points (hea and hea-runtime) start under KPSP by default when [kpsp].enabled is true.
- The supervisor monitors an event-loop heartbeat, detects an unexpected worker exit and enforces an external worker-shutdown deadline.
- Incident JSON is persisted locally with owner-only file permissions; the emergency presenter uses a blue Tk window when available and a terminal fallback otherwise.
- ModuleManager.stop_all() still has no internal overall deadline. The supervisor bounds the lifetime of the HEA worker process from outside that process.
- HostConfig.shutdown_timeout_seconds is not repurposed by KPSP; the independent deadline is configured under [kpsp].
- The local help_docs/ directory now contains a README and KPSP recovery checklist. The GitHub URL embedded in the QR remains unverified until this branch is published.

KPSP must integrate with these real interfaces rather than assume that a separate operating-system kernel or watchdog already exists.

## 4. Proposed architecture

The preferred architecture separates the minimal KPSP supervisor from the HEA worker process.

~~~text
        User / local desktop
                |
        KPSP Supervisor
        - owns incident latch
        - watches worker exit
        - validates bounded incident messages
        - owns emergency screen
        - has no LLM or memory dependency
                |
       local private IPC channel
                |
           HEA Worker
        - HEARuntime / Host
        - trusted registered modules
        - EFES, LM, LRMM, LLM, etc.
        - reports critical failure metadata
~~~

### 4.1 Supervisor responsibilities

The supervisor should:

- Start one explicitly configured HEA worker executable using a fixed argument vector; it must not execute a command supplied by a model, event payload or incident report.
- Keep the incident latch and emergency presentation outside the worker's Python object graph.
- Receive only bounded, schema-validated incident messages over a private local channel.
- Detect an unexpected worker exit even when the worker cannot send a final message.
- Enforce a configurable cleanup deadline independently of the worker.
- Display the emergency screen after the worker has stopped or has been isolated.
- Fall back to a plain terminal message if its graphical interface cannot start.
- Exit after the operator closes the incident screen. It must not relaunch the worker automatically.

The supervisor should be a small, trusted component. It must not load model weights, open screenshots, inspect arbitrary application windows, interpret untrusted model output or have a general shell-command interface.

### 4.2 Worker responsibilities

The HEA worker should:

- Publish a KPSP incident message when a critical failure is detected at a trusted boundary.
- Stop accepting new work as soon as the incident latch is set.
- Revoke or invalidate outstanding execution approvals through the existing execution boundary.
- Ask the Host to stop modules in reverse dependency order.
- Close the event bus and explicitly configured persistence services.
- Send a final cleanup summary when possible.
- Exit without attempting autonomous recovery.

The worker must not depend on the emergency screen to complete cleanup. If the GUI fails, the worker must still be able to stop.

### 4.3 IPC contract

The worker-to-supervisor channel is a private inherited Unix socketpair. Its newline-delimited UTF-8 JSON messages are limited to 2,048 bytes. The supervisor rejects duplicate JSON keys at every object depth, unknown message types, extra fields, unhashable or invalid field types, unknown incident codes and oversized records. The small IPC envelope is validated separately from the incident record; persisted incident records are validated by the typed Incident model and assets/kpsp/incident.schema.json.

The only worker-reported global-stop code currently accepted is KPSP-CORE-001, used for an unexpected top-level CLI runtime exception. KPSP-WATCH-001 and KPSP-EXIT-001 are generated by the supervisor itself. Security, module, audit and memory codes remain in the catalogue but are not accepted from the worker until their detectors, worker-side latching and containment policies are implemented. This prevents a component-level memory or audit error from being promoted accidentally to a whole-process stop. The supervisor latches the first accepted incident and also watches the process exit status because a process may disappear before sending a message.

The incident record contains identifiers, timestamps, state and cleanup outcomes. It does not contain exception text, prompts, model responses, file contents, screenshots, audio, passwords, tokens or encrypted-memory payloads.

## 5. Severity and containment policy

KPSP distinguishes a component failure from a failure of the whole runtime.

| Level | Meaning | Required response |
|---|---|---|
| NOTICE | A bounded operation failed but was handled. | Report the operation error; continue only if its caller's contract permits it. |
| DEGRADED | An optional component is unavailable or has failed. | Isolate that component, mark it unavailable and keep unrelated services running. |
| CRITICAL | A core runtime or security invariant can no longer be trusted. | Latch KPSP, deny new work and stop the HEA worker. |
| FATAL | The worker exits unexpectedly or cannot complete its critical path. | Supervisor contains the worker and displays the emergency screen. |

A module with state FAILED does not automatically mean the entire runtime must stop. The module's declared criticality and dependency graph must determine whether it can be isolated safely.

### 5.1 Proposed incident codes

The initial catalogue is in assets/kpsp/incident-catalog.json.

| Code | Trigger | Default scope |
|---|---|---|
| KPSP-CORE-001 | A top-level HEA CLI startup/runtime exception escapes its managed boundary. | Global stop |
| KPSP-SEC-001 | A core permission, execution-boundary or invariant check fails in a way that makes continued operation untrustworthy. | Global stop |
| KPSP-AUDIT-001 | Required audit persistence is unavailable or cannot be verified while the protected operation requires it. | Deny protected operations; global stop if the core policy cannot be maintained |
| KPSP-MEM-001 | Encrypted memory authentication or integrity validation fails. | Isolate memory-dependent features; global stop only if memory is a required core dependency |
| KPSP-MOD-001 | A required core module cannot start or stop and the remaining runtime cannot be trusted. | Global stop |
| KPSP-WATCH-001 | The worker's event-loop heartbeat is not renewed before the configured lease deadline. | Global stop |
| KPSP-EXIT-001 | Worker exits unexpectedly without a clean-stop record. | Supervisor containment |
| KPSP-DISPLAY-001 | The emergency graphical screen cannot be rendered. | Terminal fallback; never restart HEA |

The catalogue is a proposed policy, not an assertion that each detector already exists.

### 5.2 Conditions that should not trigger a global panic

The following are normally handled at the narrowest applicable boundary:

- An LLM endpoint is unavailable, returns malformed output or times out.
- A Vision model returns invalid or unsupported structured output.
- An optional speech, avatar, desktop or cursor backend is unavailable.
- A user cancels a request or requests an ordinary graceful shutdown.
- A single task fails while Host, security boundaries and dependent state remain consistent.
- An optional module reports FAILED but has no critical dependants.

Invalid model output remains untrusted data and must be rejected by its parser. It must not be interpreted as a KPSP command.

## 6. Incident state machine

A KPSP incident is a one-way transition for one worker run.

~~~text
ACTIVE
  |
  | trusted critical trigger
  v
TRIPPED
  |
  | latch set; new work denied
  v
QUIESCING
  |
  | cleanup complete or deadline expires
  v
HALTED
  |
  | supervisor validates incident and worker exit
  v
PRESENTING
  |
  | operator acknowledges/closes screen
  v
CLOSED
~~~

If the worker cannot communicate, the supervisor records an unexpected-exit incident and follows the same containment and presentation path. If the emergency UI fails, the state becomes a terminal fallback path; the supervisor must not attempt to restart the worker.

### State invariants

- TRIPPED can be entered only once per worker run.
- No transition returns to ACTIVE.
- New execution requests are denied after TRIPPED.
- Cleanup is best effort but always bounded by the supervisor deadline.
- A cleanup timeout is recorded as partial or failed.
- PRESENTING is owned by the supervisor, not by the failed worker.
- Closing the screen does not start HEA again.

## 7. Critical trip sequence

The proposed sequence is:

1. **Latch.** Atomically mark the incident as active. Ignore repeated trip requests after recording that they were duplicates.
2. **Deny.** Refuse new work, external dispatches and execution approvals. Revoke or invalidate pending approval credentials.
3. **Quiesce.** Stop accepting new tasks and request cancellation of cancellable in-flight work. Do not start new retries.
4. **Stop modules.** Ask Host/ModuleManager to stop in reverse dependency order. Record each success and failure.
5. **Close security and persistence services.** Close the execution boundary and flush required audit records. Close encrypted memory only through its normal store API. Never read secrets merely to build the incident screen.
6. **Enforce deadline.** The supervisor waits only for the configured KPSP cleanup deadline. If the worker remains alive, it may terminate only that isolated HEA worker process, never the operating system or unrelated applications.
7. **Record.** Persist one bounded, redacted incident record. A failed log write must not prevent presentation.
8. **Present.** Render the blue emergency screen in the supervisor. If rendering fails, write the fallback message to stderr and a local terminal.
9. **Wait for operator.** Do not resume, retry, replay or relaunch the failed worker.

The exact deadline must be configurable and validated. It should be benchmarked against normal module shutdown on the target machine; it must not be selected solely from a generic guess.

## 8. Signal and exception handling

KPSP must not perform GUI work, asynchronous shutdown, logging I/O, memory access or Python object traversal inside an operating-system signal handler.

A signal handler, where supported, may only set a simple notification flag or write a byte to a pre-opened control pipe. Normal supervisor code performs the actual incident transition.

The implementation must not blanket-catch BaseException and silently swallow KeyboardInterrupt, SystemExit or GeneratorExit. Ordinary Exception boundaries should classify recoverable failures. A process-level supervisor handles worker termination that cannot be handled safely inside Python.

Native crashes, segmentation faults, SIGKILL, OS OOM termination, power loss and machine-level failures are outside the guarantee of an in-process handler. The external supervisor can detect some worker exits, but it cannot guarantee that the operating system will keep the supervisor alive.

## 9. Emergency screen contract

The default screen is a blue, high-contrast local panel. Its purpose is to explain that HEA has stopped, not to imitate an operating-system crash or suggest that the whole PC is broken.

The canonical visual settings are in assets/kpsp/screen-theme.json. The English and Spanish copy templates are:

- assets/kpsp/screen-message.en.txt
- assets/kpsp/screen-message.es.txt

The screen should contain only:

- HEA stopped safely.
- A short, non-sensitive reason category.
- Stable incident code and random incident ID.
- Timestamp.
- Cleanup status: complete, partial or unknown.
- A statement that HEA will not restart automatically.
- A concise recovery instruction and the help QR code.

The screen must not display full tracebacks, environment variables, usernames, local file contents, passwords, access tokens, prompts, model outputs, captured screen data or private memory.

If the primary GUI is unavailable, print assets/kpsp/screen-message.en.txt (or screen-message.es.txt when Spanish is explicitly selected) to stderr and optionally show the terminal artwork. The older message.txt is retained unchanged for compatibility but is not the canonical v0.1 screen template. The fallback must not import the desktop stack or call an LLM.

## 10. Incident record and diagnostics

The JSON Schema at assets/kpsp/incident.schema.json defines the proposed public incident record.

Recommended fields include:

- schema version, incident ID and stable error code;
- severity and UTC timestamp;
- component ID and Host state;
- whether new actions were blocked;
- cleanup result and modules that exceeded the deadline;
- a bounded reference to a local diagnostic log, if one exists.

The public incident record is a summary, not a crash dump. Detailed local logs, when required for debugging, must be protected by restrictive file permissions and a separate retention policy. KPSP must never create an unbounded memory dump by default.

KPSP records are diagnostic metadata and must not become automatic training data.

## 11. Privacy and security constraints

- Do not upload incidents to a remote server automatically.
- Do not transmit incident details through the QR code.
- Do not include raw user content, chat transcripts, screen frames, cursor history, audio or model prompts in the emergency UI.
- Do not expose keys, credentials, passphrases, access tokens or decrypted memory.
- Do not let the worker select arbitrary executable paths or shell commands through a failure message.
- Validate all IPC messages, cap their size and reject unknown fields.
- Treat the worker's incident message as untrusted input even though it came from a child process.
- Keep the supervisor's UI assets static and local.
- The QR code contains a static documentation URL only; it is not a remote telemetry channel.

## 12. Recovery procedure

The recovery checklist is maintained in assets/kpsp/recovery-checklist.md. At a minimum:

1. Read the incident code and timestamp.
2. Confirm that the HEA worker is no longer running.
3. Review only the named local diagnostic log; do not publish logs without checking them for private data.
4. Identify the affected component and the first failure in the timeline.
5. Preserve relevant project data and encrypted-memory backups before attempting repairs.
6. Correct the underlying cause before launching a fresh HEA process.
7. Start HEA manually and verify Host health before enabling optional modules or external capabilities.

KPSP must not automatically delete, overwrite, migrate or repair user data as part of a panic response.

## 13. QR help destination

The existing QR artwork was reconstructed and decoded locally. Its exact payload is:

~~~text
https://github.com/HEA-Project/HEA/tree/master/help_docs
~~~

The payload is recorded separately in assets/kpsp/qr_payload.txt so it can be regenerated and checked. The QR's contents were verified, but the remote page's availability was not. The local help_docs/ directory now contains a README and a recovery checklist. The link will resolve to the repository's published content only after the matching repository and branch are public.

## 14. Runtime implementation

KPSP v0.2.0 implements the following:

1. src/hea/kpsp/supervisor.py starts and owns one HEA worker process without using a shell.
2. A private inherited Unix socketpair carries a small newline-delimited JSON protocol. The supervisor accepts only ready, heartbeat, clean_exit and allowlisted incident messages with exact fields and bounded values.
3. src/hea/kpsp/worker.py supplies the worker-side IPC API. The long-lived heartbeat is scheduled on the HEA asyncio event loop, so a blocked loop stops renewing the lease.
4. src/hea/kpsp/incident.py provides a typed, validated incident record, a one-shot latch and atomic local persistence.
5. src/hea/kpsp/screen.py renders the local blue Tk emergency window with Tux and the static documentation QR. If Tk or a display server is unavailable, it writes the localized message, incident identifiers, artwork and QR to stderr.
6. Both hea and hea-runtime use the supervisor by default. --check and --llm-health remain short diagnostic operations and are not wrapped in a worker.
7. The default lease is 2 seconds, the heartbeat timeout is 15 seconds, startup timeout is 30 seconds and worker shutdown deadline is 5 seconds. These values are configurable under [kpsp].
8. Incident files are stored beneath logs/kpsp/incidents/. New directories are created with mode 0700 and files with mode 0600. The incident record contains only fixed catalogue copy and validated identifiers; no traceback, prompts, model output, memory data or credentials are sent over IPC or shown on the emergency screen.
9. The static assets are included in the project distribution through setuptools data files. The repository's help_docs directory contains the recovery landing page and checklist.
10. Automated tests use synthetic child processes for normal exit, unexpected exit and lease expiry. They do not crash the host OS or unrelated processes.

### Trigger coverage

Automatically detected in this increment:

- KPSP-CORE-001: an unexpected top-level runtime exception reported by either CLI entry point.
- KPSP-WATCH-001: the worker misses its heartbeat lease or does not become ready before the startup deadline.
- KPSP-EXIT-001: the worker exits without a validated clean-stop message.

Catalogued but not yet connected to every originating subsystem:

- KPSP-SEC-001, KPSP-MOD-001, KPSP-AUDIT-001 and KPSP-MEM-001 remain catalogue entries only. Their detector wiring, worker-side latching and separate component/policy handling are future work.
- KPSP-DISPLAY-001 is handled as a presentation fallback rather than persisted as a second incident, avoiding recursive panic handling when the screen itself fails.

### Explicit limitations

- The independent process supervisor currently requires POSIX and uses a Unix socketpair. Windows support is not implemented.
- KPSP supervises the hea and hea-runtime CLI launchers. Python applications that instantiate Host or HEARuntime directly inside another process do not automatically gain external process supervision.
- The supervisor signals only the HEA worker PID. The worker remains attached to the terminal so hea-runtime can receive interactive input. HEA must not delegate critical work to unmanaged child processes.
- The desktop screen requires Tkinter and a working display. A terminal fallback is always attempted if GUI initialization or rendering fails.
- If the supervisor socket disappears, the worker's event-loop heartbeat requests a local SIGTERM and the CLI performs its normal cleanup when the event loop is able to run again. This does not guarantee recovery from a worker stuck indefinitely inside an uninterruptible native call.
- KPSP cannot protect against power loss, OS/kernel failure, hardware faults, system-wide OOM, or forced termination of both supervisor and worker before the worker can observe the disconnect.
- A heartbeat proves that the worker's event loop is making progress; it does not prove that every subsystem is healthy or that a specific awaited operation will finish.
- A cleanup deadline is enforced by terminating the worker process if necessary. In that case, cleanup is reported as partial; no claim is made that every module or data writer completed its shutdown.
- KPSPConfig.enabled = false intentionally bypasses the supervisor and should only be used for controlled diagnostics.

KPSP does not reboot or power off the PC, does not auto-restart HEA and does not execute commands received from the worker or from model output.

## 15. Acceptance criteria and verification

The v0.2.0 implementation is accepted for repository review when:

- the supervisor can launch and monitor a worker through a private IPC channel;
- a normal worker exit does not create a panic record;
- an unexpected exit creates one incident, stores it with restrictive permissions and invokes the presenter once;
- a missing heartbeat leads to bounded worker termination and a partial cleanup status when forced termination is necessary;
- incident messages reject unknown codes, unknown fields and invalid values;
- the screen uses only static local assets and validated incident fields;
- terminal fallback remains available when Tkinter or the display server is unavailable;
- both CLI entry points start through KPSP by default on supported POSIX systems;
- existing Host and HEARuntime lifecycle tests continue to pass.

The current automated suite tests the supervisor and its worker protocol with synthetic subprocesses. A manual visual review of the Tk window on the target desktop remains a release check; automated tests do not claim to validate how the screen looks on every display server or font configuration.

## 16. Version history and status

| Version | Change | Status |
|---|---|---|
| 0.1.0 | Initial fail-stop protocol specification, incident catalogue, screen assets and recovery procedure. | Documentation/assets prepared. |
| 0.2.0 | Added POSIX worker supervisor, bounded IPC/heartbeat, incident persistence, emergency presentation, CLI integration and tests. | Runtime implemented; trigger coverage partial; target-desktop visual review pending. |

**Current conclusion:** KPSP v0.2.0 has a working POSIX application-level supervisor for HEA's CLI launchers, with partial automatic incident coverage. It is not an operating-system kernel panic handler and must not claim that it can prevent every PC crash.
