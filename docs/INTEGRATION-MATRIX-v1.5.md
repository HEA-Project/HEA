# HEA v1.5.0 Integration Matrix

| Component | v1.5 status | Evidence / limitation |
|---|---|---|
| Host, contracts and module runtime | Retained | Same-process module lifecycle |
| LLM/chat/memory/EFES/ACP/identity | Retained | Prior release behavior and tests |
| Speech pipeline | Retained | Caller-supplied WAV only; no playback |
| GS/avatar JSON bridge | Retained | Godot GDScript remains example only |
| Pillow image loader | Implemented optional | PNG/JPEG/WEBP; bounds and metadata stripping |
| Loopback llama.cpp VLM adapter | Implemented | Multimodal image data URI; no tools, proxy or redirects |
| HEARuntime vision service | Integrated optional | Explicit backend injection and explicit file path |
| Vision result trust label | Implemented | Every result is marked untrusted |
| Vision runtime events | Implemented | Metadata only, no path/prompt/image/result text |
| Real vision model execution | Not verified | Tests use a local synthetic HTTP server |
| Camera, remote URL, cloud VLM | Not included | Out of scope |
| Image/response persistence | Not included | No automatic memory writes |

## Data-flow guarantees

- The original source image is read locally and normalized in memory.
- The VLM endpoint must be a loopback URL; proxies and HTTP redirects are disabled.
- The request includes no tool/function-calling declarations.
- Vision output is marked untrusted and is not automatically stored as a memory or identity claim.
- Runtime events contain only bounded operational metadata.
