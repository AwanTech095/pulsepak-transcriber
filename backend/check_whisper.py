"""Check a deployed service or transcribe one short file; never auto-retry paid work."""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Service base URL printed by deployment")
    parser.add_argument("--audio", type=Path, help="Omit to check /health only")
    parser.add_argument("--language", choices=["auto", "pa", "ur", "en"], default="auto")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--timeout", type=float, default=180, help="Request timeout in seconds; increase for a cold GPU worker")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Timeout must be positive.")
    target = urlsplit(args.url)
    if target.scheme != "https" and not (target.scheme == "http" and target.hostname in {"localhost", "127.0.0.1"}):
        parser.error("Use HTTPS for a remote server; HTTP is supported only for localhost.")
    if not target.hostname or target.username or target.password or target.query or target.fragment:
        parser.error("Provide a plain service base URL without credentials, query, or fragment.")
    if args.audio and (not args.audio.is_file() or not 0 < args.audio.stat().st_size <= 25 * 1024 * 1024):
        parser.error("Choose a nonempty audio file up to 25 MiB.")
    token = os.getenv("WHISPER_API_TOKEN") or getpass.getpass("Whisper service token (hidden): ")
    try:
        with httpx.Client(timeout=args.timeout, headers={"Authorization": f"Bearer {token}"}, follow_redirects=False) as client:
            base = args.url.rstrip("/")
            if args.audio:
                with args.audio.open("rb") as audio:
                    response = client.post(
                        base + "/transcriptions",
                        params={"language": args.language},
                        headers={"Content-Type": "application/octet-stream", "Content-Length": str(args.audio.stat().st_size)},
                        content=audio,
                    )
            else:
                response = client.get(base + "/health")
        if response.status_code == 303:
            print("The host exceeded its synchronous request window. Check its dashboard before resubmitting; work may still be running.", file=sys.stderr)
            return 1
        if response.status_code != 200:
            print(f"Service returned HTTP {response.status_code}: {response.text[:500]}", file=sys.stderr)
            return 1
        result = response.json()
        if not args.audio:
            print(json.dumps(result, indent=2))
            return 0
        directory = args.output_dir / uuid4().hex
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "transcript.txt").write_text(result["text"] + "\n", encoding="utf-8")
        print(f"Saved transcript and metadata to {directory.resolve()}")
        print(json.dumps(result.get("timings", {}), indent=2))
        return 0
    except httpx.RequestError:
        print("Connection failed or timed out. No automatic retry was attempted; check the service before resubmitting.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
