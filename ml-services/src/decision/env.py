"""Minimal .env loader for the decision service.

Reads ml-services/.env (KEY=VALUE lines, # comments). Variables that are already
set in the real environment win. Values are never printed or logged.
"""
from __future__ import annotations

import os
from pathlib import Path

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"  # ml-services/.env
_loaded = False


def load_env(path: Path | None = None) -> None:
    global _loaded
    if _loaded and path is None:
        return
    p = path or _ENV_PATH
    if p.is_file():
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    _loaded = True


def get(name: str, default: str | None = None) -> str | None:
    load_env()
    val = os.environ.get(name)
    return val if val not in (None, "") else default
