"""One text-only clinical extraction check; isolated from app/database approvals."""

import argparse
from datetime import datetime, timezone
from html import escape
import json
import math
from pathlib import Path
import sys
from uuid import uuid4

import httpx
from pydantic import ValidationError

from main_app.clinical_extraction import (
    MODEL, PROMPT_PATH, PROMPT_VERSION, ExtractionError, build_request,
    load_json, parse_response, request_once, text_hash,
)
from main_app.config import load_openai_key

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "tests/fixtures/clinical_extraction"


def save_json(directory, name, data):
    (directory / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def review_html(source, content, *, input_notice=None):
    notice = input_notice or 'Standalone test. File input approval has not been verified.'
    sections = []
    for group, items in content.model_dump().items():
        rows = []
        for item in items:
            evidence = item.pop("evidence")
            details = escape(json.dumps(item, ensure_ascii=False, indent=2))
            quotes = "".join(f"<blockquote>{escape(span['quote'])}</blockquote>"
                             f"<small>Source characters {span['start']}–{span['end']} (end exclusive)</small>"
                             for span in evidence)
            rows.append(f"<tr><td><pre>{details}</pre></td><td>{quotes}</td></tr>")
        body = ("<table><thead><tr><th>Extracted item</th><th>Evidence from English text</th></tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table>") if rows else "<p>No supported item extracted.</p>"
        sections.append(f"<section><h2>{escape(group.replace('_', ' ').title())}</h2>{body}</section>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>Clinical extraction review</title><style>"
            "body{font:16px system-ui;margin:2rem auto;max-width:1150px;padding:0 1rem;color:#17243a}"
            "table{border-collapse:collapse;width:100%;table-layout:fixed}td,th{border:1px solid #ccd4df;"
            "padding:1rem;vertical-align:top;text-align:left}pre,blockquote{white-space:pre-wrap;"
            "overflow-wrap:anywhere;margin:0}small{display:block;margin:.4rem 0 1rem;color:#526078}"
            "section{margin:2rem 0}aside{background:#edf3fa;padding:1rem}</style>"
            f"<h1>Clinical extraction review</h1><aside>{escape(notice)} "
            "Schema and quote checks do not establish clinical correctness or completeness. "
            "Compare every item, denial, missing detail and omission with the source. This page does "
            "not approve or save a clinical record.</aside><h2>Input English transcript</h2>"
            f"<pre>{escape(source)}</pre>{''.join(sections)}</html>")


def run_check(source, directory, key, *, input_label, prompt, timeout=180, transport=None):
    payload = build_request(source, prompt)
    directory.mkdir(parents=True, exist_ok=False)
    # Snapshot request and source before billing; Authorization is never serialized.
    (directory / "source-transcript.txt").write_bytes(source.encode("utf-8"))
    save_json(directory, "request.json", payload)
    metadata = {
        "created_at": datetime.now(timezone.utc).isoformat(), "model": MODEL,
        "prompt_version": PROMPT_VERSION, "prompt_sha256": text_hash(prompt),
        "schema_sha256": text_hash(json.dumps(payload["response_format"], sort_keys=True)),
        "source_sha256": text_hash(source), "source_characters": len(source),
        "input_label": input_label, "input_mode": "standalone_unverified_english_text",
        "database_approval_verified": False, "human_review_required": True,
        "semantic_accuracy_verified": False, "status": "pending", "automatic_retries": 0,
    }
    save_json(directory, "metadata.json", metadata)
    try:
        response, timing = request_once(payload, key, transport=transport, timeout=timeout)
        metadata.update(timing)
        # Persist even refused, truncated, malformed or non-200 responses before parsing.
        # Redact the supplied key defensively in case an error response echoes it.
        raw_bytes = response.content.replace(key.encode("utf-8"), b"[REDACTED]")
        (directory / "raw-response.txt").write_bytes(raw_bytes)
        try:
            document = load_json(raw_bytes)
            save_json(directory, "raw-response.json", document)
            if isinstance(document, dict):
                metadata.update(usage=document.get("usage"), returned_model=document.get("model"))
        except ValueError:
            pass
        content, raw = parse_response(response, source)
        metadata.update(usage=raw.get("usage"), returned_model=raw.get("model"))
        # Content is published only after every structural/evidence check passes.
        (directory / "review.html").write_text(review_html(source, content), encoding="utf-8")
        save_json(directory, "extracted-content.json", content.model_dump())
        validation = {"status": "passed", "schema_valid": True, "evidence_valid": True,
                      "semantic_accuracy_verified": False, "human_review_required": True,
                      "item_counts": {group: len(getattr(content, group))
                                      for group in type(content).model_fields}}
        metadata["status"] = "validated_needs_review"
    except (ExtractionError, ValidationError, httpx.RequestError) as exc:
        if isinstance(exc, ExtractionError):
            code = str(exc)
        elif isinstance(exc, ValidationError):
            code = "schema_invalid"
        else:
            code = "connection_or_timeout"
        metadata.update(status="failed", failure_code=code)
        validation = {"status": "rejected", "failure_code": code,
                      "human_review_required": True, "semantic_accuracy_verified": False}
    save_json(directory, "validation.json", validation)
    save_json(directory, "metadata.json", metadata)
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--transcript", type=Path, help="Saved English UTF-8 plain text, not audio/JSON")
    source_group.add_argument("--fixture", choices=["history", "plan"], help="Use only the source text of a synthetic fixture")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/clinical-extraction")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--dry-run", action="store_true", help="Check settings only; no key read, request or output files")
    args = parser.parse_args(argv)
    try:
        if args.fixture:
            source = json.loads((FIXTURES / f"{args.fixture}.json").read_text(encoding="utf-8"))["source_text"]
            label = f"synthetic_fixture:{args.fixture}"
        else:
            source = args.transcript.read_bytes().decode("utf-8-sig")
            label = args.transcript.name
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
        build_request(source, prompt)
        if not math.isfinite(args.timeout) or not 1 <= args.timeout <= 600:
            parser.error("Timeout must be between 1 and 600 seconds.")
    except (OSError, UnicodeError, ValueError, KeyError):
        parser.error("Use an existing nonempty UTF-8 English transcript up to 30,000 characters and a valid prompt.")
    print(f"Extraction model: {MODEL} | Source characters: {len(source)}")
    print("Standalone file test; database approval is not verified and no clinical record is saved.")
    if args.dry_run:
        print(f"Source SHA256: {text_hash(source)}")
        print("Dry run passed. No API key read, request made or output files created.")
        return 0
    try:
        key = load_openai_key()
    except (OSError, ValueError):
        parser.error("Check OPENAI_API_KEY configuration in backend/.env.")
    if not key:
        parser.error("Set OPENAI_API_KEY in backend/.env; an existing environment variable takes priority.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.output_dir / f"{stamp}-{uuid4().hex[:8]}"
    print("Sending one text-only extraction request. This uses API quota/billing; no automatic retry.")
    try:
        metadata = run_check(source, directory, key, input_label=label, prompt=prompt, timeout=args.timeout)
    except OSError:
        print("Could not save the test files. Inspect the output folder before retrying; a request may have been billed.", file=sys.stderr)
        return 1
    print(f"Output folder: {directory.resolve()}")
    if metadata["status"] == "failed":
        print(f"Extraction failed: {metadata['failure_code']}. Inspect metadata.json, validation.json and any raw response before retrying.", file=sys.stderr)
        return 1
    print("Schema and quote checks passed. Open review.html and compare with the source before accepting any facts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
