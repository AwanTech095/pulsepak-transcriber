"""Normalize a saved transcript into a separate copy; unknown model suggestions require review."""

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
GLOSSARY = Path(__file__).parent / "terminology/english_terms.json"
PROMPT = Path(__file__).parent / "prompts/normalize_english_terms.txt"
PROTECTED = {"نہیں", "نہ", "مت", "بغیر", "ملی", "گرام", "ملیگرام", "ملغ", "لیٹر"}
EDIT_SCHEMA = {"type": "object", "properties": {
    "edits": {"type": "array", "items": {"type": "object", "properties": {
        key: {"type": "string"} for key in ("original", "replacement", "reason")},
        "required": ["original", "replacement", "reason"], "additionalProperties": False}}},
    "required": ["edits"], "additionalProperties": False}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def boundary_matches(text, phrase):
    return list(re.finditer(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


def dictionary_edits(text, glossary):
    targets = {}
    for term in glossary["terms"]:
        target = term["english"]
        if not re.fullmatch(r"[A-Za-z]+(?:[ -][A-Za-z]+)*", target):
            raise ValueError("Dictionary target must be an English spelling without numbers.")
        for variant in term["variants"]:
            if (not variant.strip() or any(c.isdigit() for c in variant)
                    or PROTECTED.intersection(variant.split())):
                raise ValueError("Dictionary contains an empty or protected source phrase.")
            if variant in targets and targets[variant] != target:
                raise ValueError("Conflicting dictionary entries.")
            targets[variant] = target
    candidates = []
    for variant, target in targets.items():
        for match in boundary_matches(text, variant):
            candidates.append({"start": match.start(), "end": match.end(),
                "original": variant, "replacement": target, "source": "dictionary"})
    # Prefer the longer phrase at each position and never overlap edits.
    chosen = []
    for edit in sorted(candidates, key=lambda item: (item["start"], -item["end"])):
        if not chosen or edit["start"] >= chosen[-1]["end"]:
            chosen.append(edit)
    return chosen


def apply_edits(text, edits):
    parts, cursor = [], 0
    for edit in sorted(edits, key=lambda item: item["start"]):
        start, end = edit["start"], edit["end"]
        if start < cursor or text[start:end] != edit["original"]:
            raise ValueError("Invalid or overlapping source span.")
        parts.extend([text[cursor:start], edit["replacement"]])
        cursor = end
    parts.append(text[cursor:])
    formatted = "".join(parts)
    if re.findall(r"\d+", text) != re.findall(r"\d+", formatted):
        raise ValueError("A replacement changed numbers.")
    return formatted


def review_suggestions(text, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("edits"), list) or len(payload["edits"]) > 30:
        raise ValueError("Unexpected model suggestions.")
    reports, seen, occupied = [], set(), []
    for item in payload["edits"]:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in ("original", "replacement", "reason")):
            raise ValueError("Invalid suggestion fields.")
        original, replacement = item["original"], item["replacement"]
        matches = boundary_matches(text, original) if original else []
        problem = None
        if len(matches) != 1:
            problem = "Source must occur exactly once as a complete phrase."
        elif len(original.split()) > 4 or any(c.isdigit() for c in original) or PROTECTED.intersection(original.split()):
            problem = "Source contains protected content or is too broad."
        elif not any("ARABIC" in unicodedata.name(c, "") for c in original):
            problem = "Source is not an Urdu-script spelling."
        elif not re.fullmatch(r"[A-Za-z]+(?:[ '-][A-Za-z]+){0,3}", replacement):
            problem = "Replacement must be a short English spelling without numbers."
        elif original in seen or any(matches[0].start() < b and matches[0].end() > a for a, b in occupied):
            problem = "Duplicate or overlapping suggestion."
        report = dict(item, status="rejected" if problem else "needs_review",
            validation_note=problem or "Source/format checks passed; meaning and audio are NOT verified.")
        if not problem:
            seen.add(original)
            occupied.append((matches[0].start(), matches[0].end()))
            report.update(start=matches[0].start(), end=matches[0].end())
        reports.append(report)
    return reports


def suggest_once(text, api_key, prompt, transport=None):
    started = perf_counter()
    with httpx.Client(timeout=httpx.Timeout(120, connect=30), transport=transport, follow_redirects=False) as client:
        response = client.post("https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"}, json={
                "model": MODEL, "temperature": 0, "max_completion_tokens": 3000, "store": False,
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": "spelling_suggestions", "strict": True, "schema": EDIT_SCHEMA}}})
    if response.status_code != 200:
        raise RuntimeError(f"OpenAI returned HTTP {response.status_code}; check model access, billing and request settings. No retry made.")
    response.raise_for_status()
    document = response.json()
    # Return raw response even for refusals/truncation so the caller can save it.
    return document, {"model": MODEL, "request_seconds": round(perf_counter() - started, 3),
        "request_id": response.headers.get("x-request-id"), "usage": document.get("usage")}


def parse_suggestions(document):
    choice = document["choices"][0]
    if choice.get("finish_reason") != "stop" or choice["message"].get("refusal"):
        raise ValueError("Model refused or returned an incomplete response.")
    return json.loads(choice["message"]["content"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, required=True, help="Existing UTF-8 transcript.txt, not an audio file")
    parser.add_argument("--dictionary-only", action="store_true", help="Offline test, no key or model request")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/normalization")
    args = parser.parse_args()
    try:
        raw = args.transcript.read_text(encoding="utf-8")
        if not raw.strip() or len(raw) > 30_000:
            parser.error("Use a nonempty transcript up to 30,000 characters for this experiment.")
        glossary_text = GLOSSARY.read_text(encoding="utf-8")
        glossary = json.loads(glossary_text)
        edits = dictionary_edits(raw, glossary)
        formatted = apply_edits(raw, edits)
        prompt = PROMPT.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        parser.error(f"Cannot prepare the transcript or dictionary ({type(exc).__name__}).")
    key = None
    if not args.dictionary_only:
        key = os.getenv("OPENAI_API_KEY", "").strip()
        if not key:
            if not sys.stdin.isatty():
                parser.error("Run interactively for the hidden key prompt, or use --dictionary-only for the offline test.")
            key = getpass.getpass("OpenAI API key (hidden; not saved): ").strip()
        if not key:
            parser.error("No API key supplied.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output_dir / f"{stamp}-{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    def save(name, value):
        (directory / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / "raw-transcript.txt").write_text(raw, encoding="utf-8")
    (directory / "formatted-transcript.txt").write_text(formatted, encoding="utf-8")
    save("applied-changes.json", edits)
    (directory / "dictionary.json").write_text(glossary_text, encoding="utf-8")
    (directory / "prompt.txt").write_text(prompt, encoding="utf-8")
    metadata = {"input_filename": args.transcript.name, "source_path": str(args.transcript.resolve()), "source_sha256": digest(raw),
        "formatted_sha256": digest(formatted), "glossary_sha256": digest(glossary_text),
        "glossary_version": glossary["version"], "prompt_sha256": digest(prompt),
        "dictionary_changes": len(edits), "model_status": "skipped" if args.dictionary_only else "pending",
        "model_suggestions_applied": False}
    save("metadata.json", metadata)
    save("model-suggestions.json", [])
    if key:
        try:
            print(f"Sending one text-only request to {MODEL}; this uses API quota/billing. No audio is retranscribed.")
            document, timing = suggest_once(formatted, key, prompt)
            save("model-response.json", document)
            metadata.update(timing)
            suggestions = review_suggestions(formatted, parse_suggestions(document))
            save("model-suggestions.json", suggestions)
            metadata.update(model_status="completed", suggestions=len(suggestions))
        except (httpx.RequestError, RuntimeError, ValueError, KeyError, IndexError, TypeError) as exc:
            metadata.update(model_status="failed", error_type=type(exc).__name__)
            save("metadata.json", metadata)
            print(f"Model review failed ({type(exc).__name__}). Local dictionary result is saved; check it before retrying. No automatic retry made.", file=sys.stderr)
            if isinstance(exc, RuntimeError):
                print(str(exc), file=sys.stderr)
            print(f"Results: {directory.resolve()}")
            return 1
    save("metadata.json", metadata)
    print(f"Results: {directory.resolve()}")
    print(f"Dictionary replacements: {len(edits)}. Model suggestions are review-only, never automatically applied.")
    print("Compare formatted-transcript.txt, applied-changes.json and model-suggestions.json against the audio.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
