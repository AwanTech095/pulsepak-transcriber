"""Label existing source/English text with audio turns; no retranscription or retranslation."""

import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
from time import perf_counter
from uuid import uuid4
import wave

import httpx

from check_timed_turns import crop_wav, make_turns, save
from check_transcript_translation import parse_translation, usage_cost

ROOT = Path(__file__).resolve().parents[1]
PROMPT = Path(__file__).parent / "prompts/align_existing_transcripts.txt"
MODEL = "gpt-4.1-mini"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def word_map(text):
    matches = list(re.finditer(r"\S+", text))
    if not matches:
        raise ValueError("Reference text is empty.")
    # Boundaries partition the complete original text, including all whitespace.
    boundaries = [0] + [match.start() for match in matches[1:]] + [len(text)]
    return [{"index": i, "word": match.group()} for i, match in enumerate(matches)], boundaries


def assign_spans(source, english, turns, document):
    rows = document.get("turns") if isinstance(document, dict) else None
    if not isinstance(rows, list) or len(rows) != len(turns):
        raise ValueError("Output must contain every turn exactly once.")
    source_words, source_bounds = word_map(source)
    english_words, english_bounds = word_map(english)
    result, prev_source, prev_english = [], 0, 0
    for turn, row in zip(turns, rows):
        if not isinstance(row, dict) or set(row) != {"id", "source_end", "english_end", "uncertain", "note"}:
            raise ValueError("Unexpected assignment fields.")
        if row["id"] != turn["id"]:
            raise ValueError("Changed, duplicate or reordered turn ID.")
        se, ee = row["source_end"], row["english_end"]
        if type(se) is not int or type(ee) is not int:
            raise ValueError("Word boundaries must be integers.")
        if not prev_source <= se <= len(source_words) or not prev_english <= ee <= len(english_words):
            raise ValueError("Out-of-range or backward assignment.")
        if type(row["uncertain"]) is not bool or not isinstance(row["note"], str):
            raise ValueError("Invalid uncertainty annotation.")
        a, b = source_bounds[prev_source], source_bounds[se]
        c, d = english_bounds[prev_english], english_bounds[ee]
        empty = se == prev_source or ee == prev_english
        result.append({**turn, "source": source[a:b], "english": english[c:d],
                       "source_char_span": [a, b], "english_char_span": [c, d],
                       "uncertain": row["uncertain"] or empty or turn["overlap"],
                       "alignment_note": row["note"], "empty_span": empty})
        prev_source, prev_english = se, ee
    if prev_source != len(source_words) or prev_english != len(english_words):
        raise ValueError("Assignment omitted trailing reference text.")
    if ''.join(t["source"] for t in result) != source or ''.join(t["english"] for t in result) != english:
        raise ValueError("Reference reconstruction failed.")
    return result


def assign_exact_spans(source, english, turns, document):
    """Locate selected words in the canonical documents; never accept model rewrites."""
    rows = document.get("turns") if isinstance(document, dict) else None
    if not isinstance(rows, list) or len(rows) != len(turns):
        raise ValueError("Output must contain every turn exactly once.")
    canonical = {"source": source.split(), "english": english.split()}
    positions = {"source": 0, "english": 0}
    computed = []
    for turn, row in zip(turns, rows):
        if (not isinstance(row, dict)
                or set(row) != {"id", "source_text", "english_text", "uncertain", "note"}
                or row["id"] != turn["id"]):
            raise ValueError("Changed, duplicate or reordered turn ID or fields.")
        boundary = {"id": row["id"], "uncertain": row["uncertain"], "note": row["note"]}
        for language in ("source", "english"):
            selected = row[language + "_text"]
            if not isinstance(selected, str):
                raise ValueError("Selected text must be a string.")
            words = selected.split()
            start = positions[language]
            end = start + len(words)
            if canonical[language][start:end] != words or end > len(canonical[language]):
                raise ValueError(f"{turn['id']}: selected {language} text changed, skipped or repeated reference words.")
            positions[language] = end
            boundary[language + "_end"] = end
        computed.append(boundary)
    # Reuse full coverage validation and canonical slicing; formatting always comes
    # from the references, never the model's returned copy.
    return assign_spans(source, english, turns, {"turns": computed})


def response_schema(ids):
    fields = {"id": {"type": "string", "enum": ids},
              "source_text": {"type": "string"}, "english_text": {"type": "string"},
              "uncertain": {"type": "boolean"}, "note": {"type": "string"}}
    return {"type": "json_schema", "json_schema": {"name": "transcript_turn_assignment", "strict": True,
        "schema": {"type": "object", "properties": {"turns": {"type": "array", "items": {
            "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}},
            "required": ["turns"], "additionalProperties": False}}}


def alignment_once(payload, prompt, key, transport=None):
    started = perf_counter()
    with httpx.Client(timeout=httpx.Timeout(180, connect=30), transport=transport, follow_redirects=False) as client:
        response = client.post("https://api.openai.com/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
            json={"model": MODEL, "temperature": 0, "max_completion_tokens": 8000, "store": False,
                  "response_format": response_schema([t["id"] for t in payload["turns"]]),
                  "messages": [{"role": "system", "content": prompt},
                               {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]})
    if response.status_code != 200:
        raise RuntimeError(f"Alignment API returned HTTP {response.status_code}. No automatic retry.")
    return response.json(), {"request_seconds": round(perf_counter() - started, 3),
                             "request_id": response.headers.get("x-request-id")}


def prepare(args):
    manifest_bytes = args.intervals.read_bytes()
    evidence = json.loads(manifest_bytes.decode("utf-8-sig"))
    raw_bytes = args.diarized_response.read_bytes()
    if digest(raw_bytes) != evidence["diarization_response_sha256"]:
        raise ValueError("Diarization response does not match reviewed manifest.")
    diarized = json.loads(raw_bytes.decode("utf-8-sig"))
    audio_hash = digest(args.audio.read_bytes())
    if audio_hash != evidence["audio_sha256"]:
        raise ValueError("Audio does not match reviewed recording.")
    with wave.open(str(args.audio), "rb") as recording:
        if recording.getcomptype() != "NONE":
            raise ValueError("Pilot requires matching uncompressed PCM WAV.")
        duration = recording.getnframes() / recording.getframerate()
    turns = make_turns(evidence["intervals"], duration, args.timing)
    anchors = {}
    for segment in diarized["segments"]:
        if segment["id"] in anchors or not isinstance(segment.get("text"), str):
            raise ValueError("Invalid diarization anchors.")
        anchors[segment["id"]] = segment
    for turn in turns:
        segments = [anchors[sid] for sid in turn["segment_ids"]]
        if any(s["speaker"] != turn["speaker"] for s in segments):
            raise ValueError("Speaker evidence mismatch.")
        turn["diarization_anchor"] = ' '.join(s["text"].strip() for s in segments)
    source_bytes, english_bytes = args.source.read_bytes(), args.english.read_bytes()
    source, english = source_bytes.decode("utf-8-sig"), english_bytes.decode("utf-8-sig")
    if len(source) + len(english) > 50000:
        raise ValueError("Pilot supports up to 50,000 reference characters combined.")
    word_map(source)
    word_map(english)
    payload = {"source_document": source, "english_document": english,
               "turns": [{k: t[k] for k in ("id", "speaker", "role", "start", "end", "overlap", "diarization_anchor")} for t in turns]}
    directory = args.output_dir / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8])
    (directory / "clips").mkdir(parents=True)
    for turn in turns:
        crop_wav(args.audio, directory / "clips" / (turn["id"] + ".wav"), turn["start"], turn["end"])
    (directory / "source-reference.txt").write_bytes(source_bytes)
    (directory / "english-reference.txt").write_bytes(english_bytes)
    (directory / "prompt.txt").write_text(PROMPT.read_text(encoding="utf-8"), encoding="utf-8")
    save(directory / "request.json", payload)
    state = {"status": "prepared", "model": MODEL, "timing": args.timing, "turns": turns,
             "alignment_method": "exact_text_selection_v2",
             "source_sha256": digest(source_bytes), "english_sha256": digest(english_bytes),
             "request_sha256": digest((directory / "request.json").read_bytes()),
             "prompt_sha256": digest((directory / "prompt.txt").read_bytes()),
             "audio_sha256": audio_hash, "manifest_sha256": digest(manifest_bytes),
             "diarization_response_sha256": digest(raw_bytes),
             "human_review_required": True, "word_timing_verified": False,
             "speaker_text_assignment_verified": False}
    save(directory / "state.json", state)
    return directory


def load_inputs(directory, state):
    for filename, field in [("source-reference.txt", "source_sha256"), ("english-reference.txt", "english_sha256"),
                            ("request.json", "request_sha256"), ("prompt.txt", "prompt_sha256")]:
        if digest((directory / filename).read_bytes()) != state[field]:
            raise ValueError("Prepared reference, request or prompt changed.")
    source = (directory / "source-reference.txt").read_bytes().decode("utf-8-sig")
    english = (directory / "english-reference.txt").read_bytes().decode("utf-8-sig")
    return source, english, json.loads((directory / "request.json").read_text(encoding="utf-8"))


def write_result(directory, state, document):
    source, english, _ = load_inputs(directory, state)
    try:
        assignment = json.loads(parse_translation(document))
        resolver = assign_exact_spans if state.get("alignment_method") == "exact_text_selection_v2" else assign_spans
        rows = resolver(source, english, state["turns"], assignment)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        write_failure_review(directory, state, source, english, document, str(exc))
        raise
    checks = {"exact_source_reconstruction": ''.join(t["source"] for t in rows) == source,
              "exact_english_reconstruction": ''.join(t["english"] for t in rows) == english,
              "uncertain_turn_ids": [t["id"] for t in rows if t["uncertain"]],
              "speaker_text_assignment_verified": False, "word_timing_verified": False,
              "note": "Exact coverage is not evidence of correct speaker assignment; listen to every turn."}
    save(directory / "assigned-turns.json", {"timing": state["timing"], "turns": rows, "checks": checks})
    save(directory / "validation.json", checks)
    for field, filename in [("source", "source-reconstructed.txt"), ("english", "english-reconstructed.txt")]:
        # Preserve original snapshot bytes, including BOM/newlines, after exact decoded reconstruction check.
        reference = "source-reference.txt" if field == "source" else "english-reference.txt"
        (directory / filename).write_bytes((directory / reference).read_bytes())
    render_review(directory, rows, state, checks)
    state.update(status="proposed_needs_audio_review", estimated_cost_usd_uncached=usage_cost(document.get("usage")))
    save(directory / "state.json", state)


def write_failure_review(directory, state, source, english, document, reason):
    """Expose rejected proposals without marking them as accepted aligned text."""
    esc = lambda s: html.escape(str(s), quote=True)
    counts = {"source": len(word_map(source)[0]), "english": len(word_map(english)[0])}
    report = {"status": "validation_failed", "reason": reason, "word_counts": counts,
              "speaker_text_assignment_verified": False,
              "accepted_alignment_created": False, "original_references_unchanged": True}
    try:
        proposal = json.loads(parse_translation(document))
        model_rows = proposal.get("turns", []) if isinstance(proposal, dict) else []
    except (ValueError, KeyError, IndexError, TypeError):
        model_rows = []
    sb, eb = word_map(source)[1], word_map(english)[1]
    previous_s, previous_e = 0, 0
    cards = []
    for i, model_row in enumerate(model_rows):
        if i >= len(state["turns"]) or not isinstance(model_row, dict):
            break
        turn = state["turns"][i]
        se, ee = model_row.get("source_end"), model_row.get("english_end")
        valid = (model_row.get("id") == turn["id"] and type(se) is int and type(ee) is int
                 and previous_s <= se <= counts["source"] and previous_e <= ee <= counts["english"])
        if not valid:
            cards.append(f'<section><h2>{esc(turn["id"])}</h2><p>Invalid boundaries/ID: no text assigned.</p></section>')
            break
        a, b = source[sb[previous_s]:sb[se]], english[eb[previous_e]:eb[ee]]
        cards.append(f'<section><h2>REJECTED PROPOSAL: {esc(turn["id"])} | {esc(turn["role"])} '
            f'| {turn["start"]:.2f}-{turn["end"]:.2f}s</h2>'
            f'<audio controls preload="none" src="clips/{esc(turn["id"])}.wav"></audio>'
            f'<div class="columns"><p dir="auto">{esc(a)}</p><p dir="auto">{esc(b)}</p></div></section>')
        previous_s, previous_e = se, ee
    report["unassigned_source_tail"] = source[sb[previous_s]:]
    report["unassigned_english_tail"] = english[eb[previous_e]:]
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Alignment diagnostic: rejected output</title>'
        '<style>body{max-width:1100px;margin:24px auto;padding:16px;font:18px system-ui}'
        'p{white-space:pre-wrap}.columns{display:grid;grid-template-columns:1fr 1fr;gap:30px}'
        'section{border-top:1px solid #aaa;padding:16px 0}h2{font-size:18px}.warning{color:#a00}audio{width:100%}</style>'
        '<h1 class="warning">Alignment failed validation</h1>'
        f'<p>{esc(reason)}</p><p>This is a diagnostic page, not an accepted speaker-labelled transcript. '
        'The saved model proposal is shown below for inspection only. Original transcripts remain unchanged. '
        'No additional API request was made to generate this page.</p>'
        '<h2>Text left unassigned by the proposal</h2><div class="columns">'
        f'<p dir="auto">{esc(report["unassigned_source_tail"])}</p>'
        f'<p dir="auto">{esc(report["unassigned_english_tail"])}</p></div>'
        '<details><summary>Complete original transcripts</summary><div class="columns">'
        f'<p dir="auto">{esc(source)}</p><p dir="auto">{esc(english)}</p></div></details>'
        + ''.join(cards) + '</html>')
    (directory / "review.html").write_text(page, encoding="utf-8")
    save(directory / "validation.json", report)
    state.update(status="validation_failed", validation_error=reason)
    save(directory / "state.json", state)


def render_review(directory, rows, state, checks):
    esc = lambda s: html.escape(str(s), quote=True)
    sections = []
    for row in rows:
        label = f'{row["role"].title()} / Speaker {row["speaker"]} | {row["start"]:.2f}-{row["end"]:.2f}s | {row["id"]}'
        warning = "Uncertain assignment: review required. " if row["uncertain"] else ""
        if row["overlap"]:
            warning += "Overlapping speech. "
        sections.append(f'<section data-id="{esc(row["id"])}"><h2>{esc(label)}</h2>'
            f'<p class="warning">{esc(warning + row["alignment_note"])}</p>'
            f'<audio controls preload="none" src="clips/{esc(row["id"])}.wav"></audio>'
            f'<div class="columns"><div><h3>Original source</h3><p dir="auto">{esc(row["source"])}</p></div>'
            f'<div><h3>Existing English translation</h3><p dir="auto">{esc(row["english"])}</p></div></div>'
            '<label><input type="checkbox"> I listened: text, speaker and interval match</label>'
            '<textarea placeholder="If incorrect, describe the problem here"></textarea></section>')
    review_meta = {"timing": state["timing"], "source_sha256": state["source_sha256"],
                   "english_sha256": state["english_sha256"], "checks": checks}
    embedded = json.dumps(review_meta, ensure_ascii=True).replace('<', '\\u003c')
    page = '''<!doctype html><html lang="en"><meta charset="utf-8"><title>Existing transcript: speaker review</title>
<style>body{max-width:1100px;margin:24px auto;padding:16px;font:18px system-ui}section{border-top:1px solid #aaa;padding:20px 0}
.columns{display:grid;grid-template-columns:1fr 1fr;gap:30px}p{white-space:pre-wrap}h2{font-size:20px}h3{font-size:16px}
audio,textarea{width:100%}textarea{display:block;margin-top:12px;min-height:55px}.warning{color:#8a4200}button{padding:12px}
@media(max-width:650px){.columns{grid-template-columns:1fr}}</style>
<h1>Conversation with speaker intervals</h1>
<p>Original source and English wording preserved. Labels are proposed, not verified. Listen to every turn.
Intervals are inherited speaker estimates, not exact word timings. Roles were assigned manually.</p>
<p>Review checks and notes are not autosaved. Download them before closing this page.</p>
<button id="download">Download alignment review</button><p id="count"></p>'''
    page += ''.join(sections) + f'<script type="application/json" id="metadata">{embedded}</script>'
    page += '''<script>
const sections = [...document.querySelectorAll('section')];
function update(){document.querySelector('#count').textContent = `${sections.filter(s=>s.querySelector('input').checked).length}/${sections.length} confirmed`;}
document.addEventListener('change',update); update();
document.querySelector('#download').addEventListener('click',()=>{
const result={...JSON.parse(document.querySelector('#metadata').textContent), reviewed_at:new Date().toISOString(),
turns:sections.map(s=>({id:s.dataset.id,confirmed:s.querySelector('input').checked,note:s.querySelector('textarea').value}))};
const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
const a=document.createElement('a'); a.href=url; a.download='transcript-alignment-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});</script></html>'''
    (directory / "review.html").write_text(page, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--intervals", type=Path)
    parser.add_argument("--diarized-response", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--english", type=Path)
    parser.add_argument("--timing", choices=["reviewed", "provider"], default="reviewed")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/transcript-alignment")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    directory = None
    try:
        inputs = [args.audio, args.intervals, args.diarized_response, args.source, args.english]
        if args.resume:
            if any(inputs) or args.timing != "reviewed":
                parser.error("Use --resume without other inputs; timing is stored in that run.")
            directory = args.resume
        else:
            if not all(inputs):
                parser.error("Supply --audio, --intervals, --diarized-response, --source and --english.")
            directory = prepare(args)
        state = json.loads((directory / "state.json").read_text(encoding="utf-8"))
        _, _, payload = load_inputs(directory, state)
        print(f'Run: {directory.resolve()}\nTurns: {len(state["turns"])} | Timing: {state["timing"]}', flush=True)
        if args.prepare_only:
            print("Prepared: no API key read, network request, transcription or translation.")
            return 0
        raw = directory / "raw-response.json"
        if raw.exists():
            write_result(directory, state, json.loads(raw.read_text(encoding="utf-8")))
            print("Used saved response; no new API call.")
        else:
            if state["status"] != "prepared":
                raise ValueError("Earlier request outcome uncertain. Inspect evidence; no automatic resubmission.")
            print("One gpt-4.1-mini text-only alignment request; uses API billing. No audio upload or retranscription.", flush=True)
            key = os.getenv("OPENAI_API_KEY", "").strip()
            if not key:
                if not sys.stdin.isatty():
                    parser.error("Run interactively for the hidden key prompt or set OPENAI_API_KEY locally.")
                key = getpass.getpass("OpenAI API key (hidden; not saved): ").strip()
            if not key:
                parser.error("No API key supplied.")
            state["status"] = "request_started"
            save(directory / "state.json", state)
            document, metadata = alignment_once(payload, (directory / "prompt.txt").read_text(encoding="utf-8"), key)
            save(raw, document)
            state["request_metadata"] = {**metadata, "usage": document.get("usage")}
            save(directory / "state.json", state)
            write_result(directory, state, document)
        print(f'Open: {directory.resolve() / "review.html"}\nExact text preservation passed; speaker/timing matching needs your listening review.')
        return 0
    except (ValueError, KeyError, IndexError, TypeError, OSError, wave.Error, RuntimeError, httpx.RequestError) as exc:
        if directory:
            print(f"Inspect saved evidence: {directory.resolve()}", file=sys.stderr)
        print(f"Alignment stopped ({type(exc).__name__}). No automatic retry; prior processing may have been billed.", file=sys.stderr)
        if isinstance(exc, RuntimeError):
            print(str(exc), file=sys.stderr)
        elif isinstance(exc, ValueError):
            print(str(exc), file=sys.stderr)
        if directory and (directory / "review.html").is_file():
            print(f'Diagnostic/review page: {directory.resolve() / "review.html"}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
