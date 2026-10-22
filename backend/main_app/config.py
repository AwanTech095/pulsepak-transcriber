"""Load the backend's one persistent credential without returning it to clients."""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_openai_key(path: Path = ENV_FILE):
    """Read OPENAI_API_KEY=... (optionally quoted); process environment takes priority.

    This intentionally supports only the backend's single key, not shell commands
    or general environment interpolation. No configuration contents are logged.
    """
    if "OPENAI_API_KEY" in os.environ:
        return os.environ["OPENAI_API_KEY"].strip()
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and name.strip() == "OPENAI_API_KEY":
            value = value.strip()
            if value.startswith(('"', "'")):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError("Check the quotes around OPENAI_API_KEY in backend/.env.")
                value = value[1:-1]
            if any(character.isspace() for character in value):
                raise ValueError("OPENAI_API_KEY in backend/.env must be a single value without spaces.")
            return value
    return ""
