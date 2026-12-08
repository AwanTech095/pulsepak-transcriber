"""Load named backend settings without returning secrets to clients."""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_setting(name: str, path: Path = ENV_FILE):
    """Read NAME=... (optionally quoted) from backend/.env; process environment takes priority.

    This intentionally supports only single named values, not shell commands or
    general environment interpolation. No configuration contents are logged.
    """
    if name in os.environ:
        return os.environ[name].strip()
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and key.strip() == name:
            value = value.strip()
            if value.startswith(('"', "'")):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError(f"Check the quotes around {name} in backend/.env.")
                value = value[1:-1]
            if any(character.isspace() for character in value):
                raise ValueError(f"{name} in backend/.env must be a single value without spaces.")
            return value
    return ""


def load_openai_key(path: Path = ENV_FILE):
    return load_setting("OPENAI_API_KEY", path)
