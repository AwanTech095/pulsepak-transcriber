"""Run the new development API on loopback only."""

import getpass
import os
import sys

import uvicorn

from main_app.app import create_app


if __name__ == "__main__":
    if "--gemini" in sys.argv:
        os.environ["GEMINI_API_KEY"] = getpass.getpass("Gemini API key (hidden): ").strip()
    uvicorn.run(create_app(), host="127.0.0.1", port=8001)
