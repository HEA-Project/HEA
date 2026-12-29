# KPSP emergency screen layout

The emergency screen is owned by the parent KPSP supervisor, never by the failed HEA worker.

## Visual hierarchy

1. Heading: HEA HAS STOPPED SAFELY.
2. Short, fixed explanation from the incident catalogue.
3. Incident code and UUID.
4. UTC timestamp and cleanup result.
5. Statement that HEA will not restart automatically.
6. Tux artwork and the static help-documentation QR code.
7. Explicit Close control; closing the screen does not relaunch HEA.

The runtime implementation is src/hea/kpsp/screen.py. It uses a blue Tkinter window when a graphical display is available and falls back to localized terminal copy if initialization or rendering fails.

## Information boundary

Only validated incident fields and fixed explanatory copy may appear. Never render exception messages, stack traces, model output, prompts, file contents, credentials, screenshots, audio or private memory.

## Fallback

The terminal fallback uses screen-message.en.txt or screen-message.es.txt, then displays the incident identifiers, Tux art and QR from local assets. It does not import the LLM, memory or desktop capture stacks.
