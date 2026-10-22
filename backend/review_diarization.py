"""Create an offline speaker/timing review from saved diarized_json. No API request or text alignment."""

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).parent / "review_templates/diarization.html"
REVIEW_SCRIPT = Path(__file__).parent / "review_templates/diarization.js"


def validate_segments(document):
    if not isinstance(document, dict) or not isinstance(document.get("segments"), list) or not document["segments"]:
        raise ValueError("Expected nonempty segments from a saved diarized_json response.")
    result, warnings, identifiers = [], [], set()
    for index, segment in enumerate(document["segments"]):
        if not isinstance(segment, dict):
            raise ValueError("Each segment must be an object.")
        start, end = segment.get("start"), segment.get("end")
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start):
            raise ValueError(f"Segment {index}: invalid start/end seconds.")
        speaker, text = segment.get("speaker"), segment.get("text", "")
        if not isinstance(speaker, str) or not speaker.strip() or not isinstance(text, str):
            raise ValueError(f"Segment {index}: expected anonymous speaker ID and reference text.")
        identifier = segment.get("id", f"segment_{index}")
        if not isinstance(identifier, str) or not identifier or identifier in identifiers:
            raise ValueError("Segment IDs must be nonempty and unique.")
        if result and start < result[-1]["start"]:
            raise ValueError("Segments must be in source start-time order; do not silently reorder them.")
        if result and start < max(item["end"] for item in result):
            warnings.append(f"{identifier}: overlapping timing; review both voices. One playback interval may contain multiple speakers.")
        identifiers.add(identifier)
        result.append({"id": identifier, "start": start, "end": end, "speaker": speaker, "reference_text": text})
    return result, warnings


def validate_review(data, review):
    if not isinstance(review, dict) or review.get("diarization_response_sha256") != data["diarization_response_sha256"]:
        raise ValueError("Saved review belongs to a different diarization response.")
    entries = review.get("segments")
    if not isinstance(entries, list) or len(entries) != len(data["segments"]):
        raise ValueError("Saved review must contain every original segment.")
    indexed = {item.get("id"): item for item in entries if isinstance(item, dict)}
    if len(indexed) != len(entries):
        raise ValueError("Saved review contains duplicate or invalid segments.")
    audio = review.get("audio_selection", {})
    duration = audio.get("duration") if isinstance(audio, dict) else None
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Saved review must include a finite audio duration.")
    last_start = -1
    for original in data["segments"]:
        entry = indexed.get(original["id"], {})
        if any(entry.get(key) != original[key] for key in ("id", "start", "end", "speaker", "reference_text")):
            raise ValueError("Saved review changed original provider evidence.")
        if any(type(entry.get(key)) is not bool for key in ("speaker_correct", "timing_correct")) or not isinstance(entry.get("note"), str):
            raise ValueError("Saved review contains invalid checkboxes or notes.")
        start, end = entry.get("reviewed_start", original["start"]), entry.get("reviewed_end", original["end"])
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start
                or end > duration + 0.001 or start < last_start):
            raise ValueError("Invalid reviewed start/end seconds.")
        last_start = start
    roles = review.get("role_mapping", {})
    if (not isinstance(roles, dict) or set(roles) - {s["speaker"] for s in data["segments"]}
            or any(value not in {"unknown", "doctor", "patient", "attendant", "other"} for value in roles.values())):
        raise ValueError("Invalid reviewed speaker roles.")
    return review


def build_review(response_path, output_root, source_path=None, english_path=None, review_path=None):
    original = response_path.read_bytes()
    segments, warnings = validate_segments(json.loads(original.decode("utf-8-sig")))
    expected_audio = None
    metadata_path = response_path.parent / "metadata.json"
    if metadata_path.is_file():
        expected_audio = json.loads(metadata_path.read_text(encoding="utf-8")).get("input_filename")
    data = {"schema_version": 1, "diarization_response_sha256": hashlib.sha256(original).hexdigest(),
        "expected_audio_filename": expected_audio, "speaker_roles_confirmed": False,
        "text_alignment_status": "not_performed", "timing_granularity": "provider_segments_not_words",
        "segments": segments, "warnings": warnings, "references": {}}
    if review_path:
        data["saved_review"] = validate_review(data, json.loads(review_path.read_text(encoding="utf-8")))
    for label, path in (("source", source_path), ("english", english_path)):
        if path:
            raw = path.read_bytes()
            data["references"][label] = {"text": raw.decode("utf-8-sig"), "sha256": hashlib.sha256(raw).hexdigest()}
    # JSON is embedded as data, never HTML. Protect the closing script delimiter.
    encoded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__REVIEW_DATA__") != 1 or template.count("__REVIEW_SCRIPT__") != 1:
        raise ValueError("Invalid review template.")
    directory = output_root / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "review.html").write_text(template.replace("__REVIEW_DATA__", encoded).replace("__REVIEW_SCRIPT__", REVIEW_SCRIPT.read_text(encoding="utf-8")), encoding="utf-8")
    (directory / "segments.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / "raw-diarization-response.json").write_bytes(original)
    if review_path:
        (directory / "imported-review.json").write_bytes(review_path.read_bytes())
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diarized-response", type=Path, required=True, help="Saved raw-response.json from check_openai_diarization.py")
    parser.add_argument("--source-transcript", type=Path)
    parser.add_argument("--english-transcript", type=Path)
    parser.add_argument("--review-json", type=Path, help="Previously exported review; retain checks/roles and edit boundaries")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/diarization-review")
    args = parser.parse_args()
    try:
        directory = build_review(args.diarized_response, args.output_dir, args.source_transcript, args.english_transcript, args.review_json)
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        parser.error(f"Cannot prepare review: {exc}")
    print(f"Review saved: {directory.resolve() / 'review.html'}")
    print("Open it, select the SAME original recording, and review speaker/timing accuracy. No API call made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
