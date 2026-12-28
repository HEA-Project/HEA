# HEA v1.3.0 Integration Matrix

| Component | v1.3 status | Evidence / limitation |
|---|---|---|
| Host and lifecycle | Integrated | Same-process module manager and dependency order |
| LLM / text chat | Integrated | Mock backend in tests; llama.cpp adapter separately configurable |
| Encrypted memory | Integrated | Chat retrieval remains opt-in |
| EFES / ACP / identity | Integrated optional services | Their v0.x limitations remain |
| VAD | Optional | Injected VAD backend; real Silero model not exercised by core suite |
| STT | Optional | Injected file backend; synthetic test backend |
| TTS | Optional | Injected file backend; synthetic test backend |
| Segment cropper | Implemented | WAV PCM sample offsets and bounded temporary files |
| Chat handoff | Implemented | One transcript per VAD segment, one RAM chat session |
| Speech pipeline | Integrated | VAD → STT → chat → TTS; single-flight lock |
| Output state | Implemented | OUTPUT_READY distinct from external playback |
| Microphone / live stream | Not included | No capture device or streaming endpoint |
| Playback | Not included | External application owns playback |
| Process isolation | Not implemented | Lifecycle modules are same-process markers |
| Hardware performance | Not measured | Must benchmark on target Arch laptop |

## Data-flow invariants

- Caller supplies the source WAV and output directory.
- The output directory must pre-exist.
- Memory retrieval is off unless the caller passes `use_memory=True`.
- Chat turns stay in RAM and are not automatically persisted.
- Temporary speech-segment files are removed at the end of the operation.
- Successful response WAV files remain in the output directory.
- Runtime completion events contain metadata only.
- The pipeline does not mark audio as SPEAKING before an external application reports playback start.
