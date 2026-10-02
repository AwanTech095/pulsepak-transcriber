"""Launch the single-user workspace on loopback only."""

import argparse
import getpass
import os

import uvicorn


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--openai", action="store_true", help="Prompt privately for an OpenAI API key for this session")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.openai:
        os.environ["OPENAI_API_KEY"] = getpass.getpass("OpenAI API key (hidden; this process only): ").strip()
    uvicorn.run("transcriber.app:create_app", factory=True, host="127.0.0.1", port=args.port)
