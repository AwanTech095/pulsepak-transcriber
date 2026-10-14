"""Manually make one paid transcription request and save its raw result for review."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx


MODELS = {"gpt-transcribe", "gpt-4o-transcribe-diarize"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="Permitted audio file, at most 25 MB")
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    parser.add_argument("--languages", nargs="+", help="Expected language codes for gpt-transcribe, e.g. ur pa en")
    parser.add_argument("--keyword", action="append", default=[], help="Relevant term; repeat this option as needed")
    parser.add_argument("--prompt", help="Brief recording context for gpt-transcribe")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/api-speech-tests"))
    args = parser.parse_args()

    if not args.audio.is_file() or not 0 < args.audio.stat().st_size <= 25_000_000:
        parser.error("Choose an existing nonempty audio file of at most 25 MB.")
    if args.model == "gpt-4o-transcribe-diarize" and (args.languages or args.keyword or args.prompt):
        parser.error("Language hints, keywords, and prompts are only used with gpt-transcribe.")
    token = os.getenv("OPENAI_API_KEY")
    if not token:
        parser.error("Set OPENAI_API_KEY in this terminal first.")

    fields = {"model": args.model}
    if args.model == "gpt-transcribe":
        if args.languages:
            fields["languages[]"] = args.languages
        if args.keyword:
            fields["keywords[]"] = args.keyword
        if args.prompt:
            fields["prompt"] = args.prompt
    else:
        fields.update(response_format="diarized_json", chunking_strategy="auto")

    started = perf_counter()
    with httpx.Client(timeout=600, follow_redirects=False) as client:
        with args.audio.open("rb") as audio:
            response = client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {token}"},
                data=fields,
                files={"file": (args.audio.name, audio, "application/octet-stream")},
            )
    elapsed = round(perf_counter() - started, 3)
    if response.status_code != 200:
        # Do not retry automatically: a timed-out or failed request may still have been billed.
        print(f"HTTP {response.status_code}; inspect the provider response and settings before retrying.")
        print(response.text[:1000])
        raise SystemExit(1)

    result = response.json()
    directory = args.output_dir / uuid4().hex
    directory.mkdir(parents=True)
    (directory / "response.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    metadata = {
        "input_filename": args.audio.name,
        "model": args.model,
        "languages_hint": args.languages,
        "keywords": args.keyword,
        "prompt": args.prompt,
        "elapsed_seconds": elapsed,
        "status": "needs_human_review",
    }
    (directory / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved response and settings to {directory.resolve()}")
    print(f"Elapsed: {elapsed} seconds. Review the text and speaker spans against the audio.")


if __name__ == "__main__":
    main()
