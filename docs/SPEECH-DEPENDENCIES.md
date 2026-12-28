# Speech engine and model provenance

HEA v1.2.0 does not vendor speech engines or speech models. The user installs and configures them separately.

| Component | Project license/status | Model/asset caution | HEA integration |
|---|---|---|---|
| whisper.cpp | MIT, according to upstream repository | Check the provenance/license of each downloaded Whisper model artifact separately | `whisper-cli` executable, local model path |
| OHF-Voice Piper engine | GPL-3.0-or-later, according to upstream licensing page | Each voice has a separate `MODEL_CARD`; inspect and preserve it when redistributing the voice | Separate Python CLI process |
| Silero VAD | Optional `silero-vad[onnx-cpu]`; upstream repo states MIT | Model ships with separately installed package; review exact package and model revision before redistribution | `SileroVADBackend` in v1.2.0; local WAV input only |

Upstream references:

- whisper.cpp repository and CLI: https://github.com/ggml-org/whisper.cpp
- whisper.cpp CLI options: https://github.com/ggml-org/whisper.cpp/tree/master/examples/cli
- OHF-Voice Piper: https://github.com/OHF-Voice/piper1-gpl
- Piper voice licensing: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md
- Piper CLI: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/CLI.md
- Silero VAD: https://github.com/snakers4/silero-vad (not included in this release)

No legal conclusion is made about the combined distribution of separate programs or models. Review the exact versions, dependencies and model cards before redistributing an application or voice model. Silero VAD is optional and not bundled by HEA; see `docs/VAD.md` for its runtime contract.
