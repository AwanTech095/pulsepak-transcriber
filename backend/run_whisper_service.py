"""Launch the independent local-model worker, separate from the Gemini app."""

import argparse
import getpass
import os

import uvicorn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["large-v3-turbo", "large-v3"], default="large-v3-turbo")
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--max-seconds", type=int, default=3600)
    args = parser.parse_args()
    if not os.getenv("WHISPER_API_TOKEN"):
        os.environ["WHISPER_API_TOKEN"] = getpass.getpass("Service token (at least 32 ASCII characters; hidden): ")
    os.environ["WHISPER_MODEL_PATH"] = args.model
    os.environ["WHISPER_MAX_AUDIO_SECONDS"] = str(args.max_seconds)
    uvicorn.run("whisper_service.app:create_app", factory=True,
                host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
