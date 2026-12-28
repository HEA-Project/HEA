# Local LLM backend

## Design

HEA v0.4.0 introduces a replaceable `LLMBackend` protocol, a deterministic mock backend and a `LlamaCppBackend` adapter. The adapter is deliberately limited to loopback HTTP addresses (`127.0.0.1`, `localhost` or `::1`), disables environment-configured HTTP proxies, caps response sizes and has a finite timeout. It does not expose tools, function calling, streaming or remote API support.

## llama.cpp server interface

The adapter uses `GET /health` and `POST /v1/chat/completions`. The official llama.cpp server documentation describes `/health` as a readiness endpoint and documents the chat-completions endpoint, including non-streaming responses and model chat-template requirements:

- https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
- https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md#api-endpoints

The project documents its chat route as OpenAI-compatible but does not claim complete compatibility. Use a model with a supported chat template. HEA does not depend on every provider-specific feature.

## Start a local server

Install/build llama.cpp separately and choose a model only after checking its model card and license. Then run the server bound to loopback, for example:

```bash
llama-server -m /path/to/model.gguf --host 127.0.0.1 --port 9931
```

Keep the model path local and do not expose the server on a LAN interface. The example is a configuration shape, not a model recommendation.

Check the server:

```bash
hea --config config/hea.toml --llm-health
```

Run the repeatable local latency benchmark:

```bash
hea-llm-benchmark --config config/hea.toml --runs 3
```

The benchmark records total request latency and only reports observed completion tokens/s when the server provides token usage. It does not measure quality or guarantee a performance level.

## Safety boundary

The backend receives messages and generation limits only. It has no event bus, memory store, filesystem access, shell, permission gate or tool registry. `tool` message roles are rejected. Generated text is untrusted output and must be validated by the caller before it is used. The LLM is not allowed to write memories, modify configuration or perform external actions.

## JSON response contracts

`JSONResponseContract` checks that the response is a JSON object with required/optional top-level fields and primitive types. It is intentionally not advertised as a full JSON Schema validator. Use it as an output-format guard, not as a security boundary.

## Model selection

No default model weights are bundled. The alias `local-model` is only a placeholder. Final choice depends on target-machine benchmarks, supported chat template, Spanish evaluation, memory consumption and the exact model license. No 3–4B model performance is claimed until measured on the target laptop.
