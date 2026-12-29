# HEA Integration Matrix v1.29.0

**Release:** 1.29.0  
**Baseline:** 1.28.0  
**Scope:** EFES I9/I10 and optional desktop modules LM/LRMM.

| Component | Input | Output | Activation | Authority / limits |
|---|---|---|---|---|
| NumericContextModulator | AppraisalProfile + declared ModulatorSignal context | New child AppraisalProfile | Explicit caller | Numeric dimensions only; UNKNOWN abstains; out-of-range rejects |
| ModulatorPipeline | Ordered trusted modulators + exact per-module contexts | Final profile + metadata trace | Explicit caller | Bounded to 16 modulators; no persistence/actions |
| Sentiment evaluate_with_trace | Same target/evidence/policy as propose_update | DispositionUpdate + evidence trace | Explicit caller | Diagnostic only; disposition algorithm unchanged |
| Lorkspace Module (LM) | Named, assigned rectangular work area | In-memory normalized WorkspaceFrame | Explicit capture call | Disabled by default; no continuous capture or storage |
| Lursor MiniModule (LRMM) | LM instance + cursor backend | Assigned-area CursorSnapshot and optional cursor-annotated WorkspaceFrame | Explicit observation/annotation | Disabled by default; movement separately opt-in |
| LM/LRMM Host registration | Host + exact LM/LRMM instances | Dependency-ordered module registration | Before Host startup | LRMM depends on LM
| VisionService byte input | Normalized image bytes from LM | Untrusted VisionResult | Explicit caller | Revalidates/normalizes in RAM; no temporary file |

## Platform backends

- Linux Wayland: `GrimCaptureBackend` and `HyprlandCursorBackend`.
- Windows: `MSSCaptureBackend` and `Win32CursorBackend`.
- Other capture/cursor implementations can be injected through the protocols.

The optional `desktop` extra supplies Pillow and MSS. The Wayland grim and Hyprland adapters use installed system commands.

## Compatibility

I9/I10 do not change existing P0–P13 serialized contracts or SentimentDisposition schema. Desktop modules are independent optional services and are not automatically registered by HEARuntime. The application must explicitly construct and register them with Host before startup.

See `docs/LM.md`, `docs/LRMM.md`, `docs/EFES-MODULATORS.md` and `docs/EFES-SENTIMENT-TRACE.md`.
