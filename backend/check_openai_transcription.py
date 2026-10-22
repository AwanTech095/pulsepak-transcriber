"""One gpt-4o-transcribe experiment with the validated reference prompt; independent of the app."""

import argparse
import getpass
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx

from check_openai_diarization import ENDPOINT, FORMATS, ROOT
from main_app.config import load_openai_key

MODEL = "gpt-4o-transcribe"
PROMPT_PATH = Path(__file__).parent / "prompts/urdu_punjabi_transcription.txt"


def transcribe_once(audio, api_key, prompt=None, timeout=600, transport=None, upload_filename=None):
    started = perf_counter()
    data = {"model": MODEL, "response_format": "json"}
    if prompt is not None:
        data["prompt"] = prompt
    wire_filename = upload_filename or audio.name
    with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(30, timeout)),
                      transport=transport, follow_redirects=False) as client:
        with audio.open("rb") as recording:
            response = client.post(ENDPOINT,
                headers={"Authorization": f"Bearer {api_key}"},
                data=data,
                files={"file": (wire_filename, recording, FORMATS[audio.suffix.lower()])})
    elapsed = round(perf_counter() - started, 3)
    if response.status_code != 200:
        detail = ""
        try:
            error = response.json().get("error", {})
            message = error.get("message") if isinstance(error, dict) else None
            if isinstance(message, str):
                message = message.replace(api_key, "[REDACTED]") if api_key else message
                message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", message)
                detail = " API detail: " + " ".join(message.split())[:1000]
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(f"OpenAI returned HTTP {response.status_code}.{detail} No automatic retry was made.")
    document = response.json()
    if not isinstance(document, dict) or not isinstance(document.get("text"), str):
        raise ValueError("OpenAI returned an unexpected response shape.")
    return document, {"model": MODEL, "language_hint": None, "input_filename": audio.name,
        "input_bytes": audio.stat().st_size, "request_seconds": elapsed,
        "upload_filename": wire_filename,
        "request_id": response.headers.get("x-request-id"), "usage": document.get("usage"),
        "prompt_enabled": prompt is not None,
        "request_settings": {"endpoint": ENDPOINT, "form_fields_except_prompt": {
            name: value for name, value in data.items() if name != "prompt"},
            "audio_content_type": FORMATS[audio.suffix.lower()],
            "temperature_explicitly_sent": "temperature" in data,
            "language_explicitly_sent": "language" in data,
            "chunking_strategy_explicitly_sent": "chunking_strategy" in data},
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt is not None else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/openai-transcribe")
    parser.add_argument("--timeout", type=float, default=600)
    prompt_options = parser.add_mutually_exclusive_group()
    prompt_options.add_argument("--prompt-file", type=Path, help="Override the validated reference prompt with a UTF-8 file")
    prompt_options.add_argument("--no-prompt", action="store_true", help="Explicitly test model behavior without a prompt")
    parser.add_argument("--dry-run", action="store_true", help="Show request settings without reading a key or making a request")
    args = parser.parse_args()
    if not args.audio.is_file() or args.audio.suffix.lower() not in FORMATS:
        parser.error("Choose an existing WAV, MP3, MP4, MPEG, MPGA, M4A, WEBM, OGG or FLAC recording.")
    if not 0 < args.audio.stat().st_size <= 25_000_000:
        parser.error("Choose a nonempty recording up to 25 MB.")
    if not 0 < args.timeout < float("inf"):
        parser.error("Timeout must be a positive finite number.")
    prompt = None
    if not args.no_prompt:
        selected_prompt = args.prompt_file or PROMPT_PATH
        try:
            prompt = selected_prompt.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            parser.error("Choose an existing UTF-8 prompt file.")
        if not prompt:
            parser.error("The transcription prompt is empty.")
    print(f"Model: {MODEL} | Input: {args.audio.name}")
    prompt_label = 'NONE (default model behavior)' if prompt is None else ('enabled from file' if args.prompt_file else 'VALIDATED REFERENCE (20261016T213504Z-1100f7ad)')
    print(f"Prompt: {prompt_label}")
    print("Request: json; automatic language detection; no diarization.")
    if args.dry_run:
        # Escape only for terminals whose encoding cannot display Urdu.
        encoding = sys.stdout.encoding or "utf-8"
        if prompt is not None:
            print(prompt.encode(encoding, errors="backslashreplace").decode(encoding))
        print("Dry run complete. No API key was read and no network request was made.")
        return 0
    key = load_openai_key()
    if not key:
        if not sys.stdin.isatty():
            parser.error("Set OPENAI_API_KEY in backend/.env, or run interactively for the hidden key prompt.")
        key = getpass.getpass("OpenAI API key (hidden; not saved): ").strip()
    if not key:
        parser.error("No API key supplied.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output_dir / f"{stamp}-{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    if prompt is not None:
        (directory / "prompt.txt").write_text(prompt, encoding="utf-8")
    try:
        print("Sending one transcription request. This uses your API account's quota/billing.")
        document, metadata = transcribe_once(args.audio, key, prompt, args.timeout)
        (directory / "raw-response.json").write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "transcript.txt").write_text(document["text"], encoding="utf-8")
        (directory / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Response saved: {directory.resolve()}")
        print(f"Elapsed: {metadata['request_seconds']} s. Review wording and writing scripts against the audio.")
        return 0
    except httpx.RequestError:
        print("Connection failed or timed out. Processing may have completed and been billed; no automatic retry was made.", file=sys.stderr)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
    except (ValueError, OSError):
        print(f"Response parsing or saving failed. Check {directory.resolve()} before resubmitting; processing may have completed.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
