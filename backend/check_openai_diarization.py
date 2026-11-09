"""Step 1: send one recording to OpenAI and save its diarized response. No app integration."""

import argparse
import getpass
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx

MODEL = "gpt-4o-transcribe-diarize"
ENDPOINT = "https://api.openai.com/v1/audio/transcriptions"
FORMATS = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".mp4": "video/mp4",
           ".mpeg": "audio/mpeg", ".mpga": "audio/mpeg", ".m4a": "audio/mp4",
           ".webm": "audio/webm", ".ogg": "audio/ogg", ".flac": "audio/flac"}
ROOT = Path(__file__).resolve().parents[1]


def transcribe_once(audio: Path, api_key: str, timeout=600, transport=None, language=None, upload_filename=None):
    """Exactly one HTTP request. A timeout never triggers an automatic resubmission."""
    started = perf_counter()
    data = {"model": MODEL, "response_format": "diarized_json", "chunking_strategy": "auto"}
    if language:
        data["language"] = language
    with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(30, timeout)),
                      transport=transport, follow_redirects=False) as client:
        with audio.open("rb") as recording:
            response = client.post(ENDPOINT,
                headers={"Authorization": f"Bearer {api_key}"},
                data=data,
                files={"file": (upload_filename or audio.name, recording, FORMATS[audio.suffix.lower()])})
    elapsed = round(perf_counter() - started, 3)
    if response.status_code != 200:
        hints = {400: "Check the supported audio format and request parameters.",
                 401: "Check your API key.", 403: "Check this project's access to the model.",
                 404: "Check model availability for your project.", 413: "Use a smaller recording.",
                 429: "Check billing, quota and rate limits before trying again."}
        detail = ""
        if response.status_code == 400:
            try:
                error = response.json().get("error", {})
                message = error.get("message") if isinstance(error, dict) else None
                if isinstance(message, str):
                    message = message.replace(api_key, "[REDACTED]") if api_key else message
                    message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", message)
                    detail = " API detail: " + " ".join(message.split())[:1000]
            except (ValueError, AttributeError):
                pass
        raise RuntimeError(f"OpenAI returned HTTP {response.status_code}. " +
            hints.get(response.status_code, "The service could not complete the request.") +
            detail + " No automatic retry was made.")
    document = response.json()
    if not isinstance(document, dict) or not isinstance(document.get("text"), str) or not isinstance(document.get("segments"), list):
        raise ValueError("OpenAI returned an unexpected response shape.")
    return document, {"model": MODEL, "language_hint": language, "input_filename": audio.name,
        "input_bytes": audio.stat().st_size, "request_seconds": elapsed,
        "request_id": response.headers.get("x-request-id"), "usage": document.get("usage")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True, help="One permitted recording; start with a short two-speaker clip")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/openai-smoke")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--language", type=str.lower, help="Optional two-letter input-language hint, e.g. ur; omitted means automatic detection")
    parser.add_argument("--dry-run", action="store_true", help="Validate the file and show request settings without a key or network request")
    args = parser.parse_args()
    if args.language is not None and not re.fullmatch(r"[a-z]{2}", args.language):
        parser.error("Language must be a two-letter input-language code, e.g. ur.")
    if not args.audio.is_file() or args.audio.suffix.lower() not in FORMATS:
        parser.error("Choose an existing WAV, MP3, MP4, MPEG, MPGA, M4A, WEBM, OGG or FLAC recording.")
    if not 0 < args.audio.stat().st_size <= 25_000_000:
        parser.error("Choose a nonempty recording up to 25 MB.")
    if args.timeout <= 0 or not args.timeout < float('inf'):
        parser.error("Timeout must be a positive finite number.")
    print(f"Model: {MODEL}")
    print(f"Input: {args.audio.name} ({args.audio.stat().st_size / 1_000_000:.2f} MB)")
    print(f"Input-language hint: {args.language or 'automatic detection'}")
    print("Request: diarized_json; automatic chunking; no prompt, translation or role assignment.")
    if args.dry_run:
        print("Dry run complete. No API key was read and no network request was made.")
        return 0
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        if not sys.stdin.isatty():
            parser.error("Run in your own interactive terminal for the hidden key prompt, or set OPENAI_API_KEY locally.")
        key = getpass.getpass("OpenAI API key (hidden; not saved): ").strip()
    if not key:
        parser.error("No API key supplied.")
    # Prepare the output destination before sending a potentially billable request.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output_dir / f"{stamp}-{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    try:
        print("Sending one transcription request. This uses your API account's quota/billing.")
        document, metadata = transcribe_once(args.audio, key, args.timeout, language=args.language)
        # Preserve the response first so later formatting errors do not require retranscription.
        (directory / "raw-response.json").write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "transcript.txt").write_text(document["text"], encoding="utf-8")
        (directory / "speaker-segments.json").write_text(json.dumps(document["segments"], ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        speakers = {item.get("speaker") for item in document["segments"] if isinstance(item, dict) and item.get("speaker")}
        print(f"Response saved: {directory.resolve()}")
        print(f"Elapsed: {metadata['request_seconds']} s | Segments: {len(document['segments'])} | Speaker IDs: {len(speakers)}")
        print("Listen to the recording and check text, language switches, speaker assignments and times. IDs are not doctor/patient roles.")
        return 0
    except httpx.RequestError:
        print("Connection failed or timed out. The request may have completed and been billed; no automatic retry was made.", file=sys.stderr)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
    except (ValueError, OSError):
        print(f"Response parsing or local saving failed. Check {directory.resolve()} before resubmitting; processing may have completed.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
