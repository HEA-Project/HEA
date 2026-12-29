"""Explicit Host registration helpers for LM and LRMM."""
from __future__ import annotations

from hea.core.modules import ModuleManifest
from .lm import LorkspaceModule
from .lrmm import LRMM


def register_desktop_modules(host, lm: LorkspaceModule, lrmm: LRMM) -> None:
    """Register LM and LRMM before Host startup, with LRMM depending on LM."""
    if not isinstance(lm, LorkspaceModule) or not isinstance(lrmm, LRMM):
        raise TypeError("lm and lrmm must be LorkspaceModule and LRMM instances")
    if lrmm.lm is not lm:
        raise ValueError("LRMM must depend on the exact LorkspaceModule instance being registered")
    state = getattr(host, "state", None)
    if state is None or getattr(state, "value", None) != "STOPPED":
        raise RuntimeError("desktop modules must be registered before Host startup")
    host.register_module(
        ModuleManifest(
            module_id=lm.module_id, version=lm.module_version,
            description="Lorkspace Module: bounded, explicit desktop/workspace capture",
        ),
        lm,
    )
    host.register_module(
        ModuleManifest(
            module_id=lrmm.module_id, version=lrmm.module_version,
            dependencies=frozenset({lm.module_id}),
            description="Lursor MiniModule: assigned-area cursor observation and optional movement",
        ),
        lrmm,
    )
