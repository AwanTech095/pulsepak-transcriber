"""One saved-transcript to English translation test using gpt-4.1-mini. No app integration."""

import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
MODEL = "gpt-4.1-mini"
PROMPT_PATH = Path(__file__).parent / "prompts/translate_transcript_english.txt"
# Standard uncached text rates, USD / million tokens; checked 17 October 2026.
INPUT_RATE, OUTPUT_RATE = 0.40, 1.60


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def translate_once(source, api_key, prompt, transport=None):
    started = perf_counter()
    with httpx.Client(timeout=httpx.Timeout(180, connect=30), transport=transport, follow_redirects=False) as client:
        response = client.post("https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"}, json={
                "model": MODEL, "temperature": 0, "max_completion_tokens": 8000, "store": False,
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": source}]})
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
        raise RuntimeError(f"OpenAI returned HTTP {response.status_code}.{detail} No automatic retry made.")
    document = response.json()
    return document, {"request_seconds": round(perf_counter() - started, 3),
        "request_id": response.headers.get("x-request-id"), "usage": document.get("usage")}


def parse_translation(document):
    choice = document["choices"][0]
    if choice.get("finish_reason") != "stop" or choice["message"].get("refusal"):
        raise ValueError("Incomplete or refused translation; inspect the raw response before retrying.")
    text = choice["message"].get("content")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("The model did not return a translation.")
    return text


def usage_cost(usage):
    if not isinstance(usage, dict):
        return None
    counts = [usage.get("prompt_tokens"), usage.get("completion_tokens")]
    if any(type(n) is not int or n < 0 for n in counts):
        return None
    # Cache discounts ignored: this is an estimate, not a billing statement.
    return round((counts[0] * INPUT_RATE + counts[1] * OUTPUT_RATE) / 1_000_000, 8)


def review_checks(source, translated):
    def numbers(text):
        normalized = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)
        return re.findall(r"\d+(?:[.,]\d+)*", normalized)
    return {"human_review_required": True, "semantic_accuracy_verified": False,
        "source_digit_strings": numbers(source), "translation_digit_strings": numbers(translated),
        "digit_sequence_matches": numbers(source) == numbers(translated),
        "note": "Digit comparison is only a review hint. Written-out numbers and names, doses, units, negations, omissions and translation meaning require human/audio review."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, required=True, help="Saved source transcript.txt, not an audio file")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/translation")
    parser.add_argument("--dry-run", action="store_true", help="Validate input/settings without reading a key or making a request")
    args = parser.parse_args()
    try:
        source_bytes = args.transcript.read_bytes()
        source = source_bytes.decode("utf-8-sig")
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        parser.error("Choose an existing UTF-8 transcript file and ensure the translation prompt exists.")
    if not source.strip() or len(source) > 30_000 or not prompt:
        parser.error("Use a nonempty source up to 30,000 characters and a nonempty prompt.")
    print(f"Translation model: {MODEL} | Source characters: {len(source)}")
    print("One text-only English translation request; no audio upload or retranscription.")
    if args.dry_run:
        print(f"Prompt: {PROMPT_PATH.name} | Source SHA256: {sha256(source_bytes)}")
        print("Dry run complete. No API key read and no network request made.")
        return 0
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        if not sys.stdin.isatty():
            parser.error("Run interactively for the hidden key prompt or set OPENAI_API_KEY locally.")
        key = getpass.getpass("OpenAI API key (hidden; not saved): ").strip()
    if not key:
        parser.error("No API key supplied.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output_dir / f"{stamp}-{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    def save(name, data):
        (directory / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / "source-transcript.txt").write_bytes(source_bytes)
    (directory / "prompt.txt").write_text(prompt, encoding="utf-8")
    metadata = {"model": MODEL, "target_language": "en", "source_path": str(args.transcript.resolve()),
        "source_sha256": sha256(source_bytes), "prompt_sha256": sha256(prompt.encode("utf-8")),
        "status": "pending", "human_review_required": True,
        "pricing": {"checked_date": "2026-10-17", "input_usd_per_million": INPUT_RATE,
            "output_usd_per_million": OUTPUT_RATE, "cache_discounts_ignored": True}}
    save("metadata.json", metadata)
    try:
        print("Sending one translation request; this uses API quota/billing.")
        document, timing = translate_once(source, key, prompt)
        save("raw-response.json", document)
        metadata.update(timing)
        metadata["estimated_cost_usd_uncached"] = usage_cost(document.get("usage"))
        translated = parse_translation(document)
        (directory / "english-transcript.txt").write_text(translated, encoding="utf-8")
        save("review-checks.json", review_checks(source, translated))
        metadata.update(status="completed", translation_sha256=sha256(translated.encode("utf-8")))
        save("metadata.json", metadata)
        print(f"Response saved: {directory.resolve()}")
        print(f"Elapsed: {metadata['request_seconds']} s | Estimated translation cost USD: {metadata['estimated_cost_usd_uncached']}")
        print("Compare the English transcript with the unchanged source and audio before accepting it.")
        return 0
    except (httpx.RequestError, RuntimeError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        metadata.update(status="failed", error_type=type(exc).__name__)
        save("metadata.json", metadata)
        if isinstance(exc, RuntimeError):
            print(str(exc), file=sys.stderr)
        else:
            print(f"Translation request or saving failed ({type(exc).__name__}). No automatic retry made.", file=sys.stderr)
        print(f"Check saved files before resubmitting; processing may have completed/billed: {directory.resolve()}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
