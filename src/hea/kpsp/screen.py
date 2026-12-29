"""Local KPSP emergency presentation with a terminal-only fallback."""
from __future__ import annotations

import locale
import os
from pathlib import Path
import sys

from hea.kpsp.incident import Incident

_SOURCE_ASSET_DIR = Path(__file__).resolve().parents[3] / "assets" / "kpsp"
_INSTALLED_ASSET_DIR = Path(sys.prefix) / "share" / "hea" / "kpsp"
_ASSET_DIR = _SOURCE_ASSET_DIR if _SOURCE_ASSET_DIR.is_dir() else _INSTALLED_ASSET_DIR


def _asset(name: str, fallback: str = "") -> str:
    try:
        return (_ASSET_DIR / name).read_text(encoding="utf-8")
    except OSError:
        return fallback


def _language() -> str:
    value = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
             or os.environ.get("LANG") or "")
    return "es" if value.lower().startswith("es") else "en"


def _message(incident: Incident) -> str:
    language = _language()
    filename = "screen-message.es.txt" if language == "es" else "screen-message.en.txt"
    template = _asset(filename, "HEA has stopped safely.\nIncident: {incident_code}\nID: {incident_id}\nTime: {occurred_at}\nCleanup: {cleanup_status}\n")
    return template.format(
        incident_code=incident.code,
        incident_id=incident.incident_id,
        occurred_at=incident.occurred_at,
        cleanup_status=incident.cleanup_status,
    )


def print_terminal_fallback(incident: Incident) -> None:
    """Print only fixed copy and validated incident fields; no traceback or user data."""
    message = _message(incident).strip()
    art = _asset("ascii_art.txt").rstrip()
    qr = _asset("qr_code.txt").rstrip()
    is_tty = bool(getattr(sys.stderr, "isatty", lambda: False)())
    if is_tty:
        sys.stderr.write("\033[44;97m")
    sys.stderr.write("\n" + message + "\n")
    sys.stderr.write(f"Component: {incident.component}\n")
    if art:
        sys.stderr.write("\n" + art + "\n")
    if qr:
        sys.stderr.write("\nDocumentation QR:\n" + qr + "\n")
    sys.stderr.write("HEA will not restart automatically. Close this window only after noting the incident.\n")
    if is_tty:
        sys.stderr.write("\033[0m")
    sys.stderr.flush()


def show_incident_screen(incident: Incident, *, show_gui: bool = True) -> None:
    if show_gui:
        try:
            _show_tk_screen(incident)
            return
        except Exception:
            pass
    print_terminal_fallback(incident)


def _show_tk_screen(incident: Incident) -> None:
    import tkinter as tk

    background = "#0078D7"
    foreground = "#FFFFFF"
    root = tk.Tk()
    root.title("HEA — Kernel Panic Security Protocol")
    root.configure(background=background)
    root.geometry("980x720")
    root.minsize(760, 600)
    root.resizable(True, True)

    outer = tk.Frame(root, bg=background, padx=28, pady=22)
    outer.pack(fill="both", expand=True)
    tk.Label(
        outer, text="HEA HAS STOPPED SAFELY", bg=background, fg=foreground,
        font=("DejaVu Sans", 23, "bold"), anchor="w",
    ).pack(fill="x", pady=(0, 12))
    tk.Label(
        outer, text=incident.summary, bg=background, fg=foreground,
        font=("DejaVu Sans", 13), justify="left", anchor="w", wraplength=880,
    ).pack(fill="x", pady=(0, 18))

    detail = (
        f"Incident code: {incident.code}\n"
        f"Incident ID: {incident.incident_id}\n"
        f"Time (UTC): {incident.occurred_at}\n"
        f"Cleanup status: {incident.cleanup_status}\n"
        f"Component: {incident.component}"
    )
    tk.Label(
        outer, text=detail, bg=background, fg=foreground,
        font=("DejaVu Sans Mono", 11), justify="left", anchor="w",
    ).pack(fill="x", pady=(0, 16))
    tk.Label(
        outer,
        text="HEA will not restart automatically. Review the local recovery checklist before starting a new process.",
        bg=background, fg=foreground, font=("DejaVu Sans", 11, "bold"),
        justify="left", anchor="w", wraplength=880,
    ).pack(fill="x", pady=(0, 14))

    media = tk.Frame(outer, bg=background)
    media.pack(fill="both", expand=True)
    tux = _asset("ascii_art.txt", "🐧")
    qr = _asset("qr_code.txt", "")
    tk.Label(
        media, text=tux, bg=background, fg=foreground,
        font=("DejaVu Sans Mono", 4), justify="left", anchor="nw",
    ).pack(side="left", fill="both", expand=True, padx=(0, 8))
    qr_frame = tk.Frame(media, bg=background)
    qr_frame.pack(side="right", anchor="n", padx=(8, 0))
    tk.Label(
        qr_frame, text="HELP DOCUMENTATION", bg=background, fg=foreground,
        font=("DejaVu Sans", 10, "bold"),
    ).pack(pady=(0, 8))
    tk.Label(
        qr_frame, text=qr, bg=background, fg=foreground,
        font=("DejaVu Sans Mono", 10), justify="left",
    ).pack()
    tk.Label(
        qr_frame, text="Scan the static QR code to open help_docs/.",
        bg=background, fg=foreground, font=("DejaVu Sans", 9),
        wraplength=240, justify="center",
    ).pack(pady=8)

    tk.Button(
        outer, text="Close", command=root.destroy, font=("DejaVu Sans", 10),
        bg="#FFFFFF", fg="#005A9E", activebackground="#E8F3FF",
        relief="flat", padx=20, pady=8,
    ).pack(anchor="e", pady=(12, 0))
    root.mainloop()
