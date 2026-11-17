"""Replay saved extraction responses locally; no key, API calls or database writes."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import httpx
from pydantic import ValidationError

from main_app.clinical_extraction import PROMPT_VERSION, ExtractionError, parse_response

ROOT = Path(__file__).resolve().parents[1]


def audit(db):
    """Return text-free diagnostics. Historical statuses and approvals are untouched."""
    rows = []
    with sqlite3.connect(Path(db).resolve(strict=True).as_uri() + '?mode=ro', uri=True) as conn:
        saved = conn.execute('SELECT payload FROM clinical_extraction_runs ORDER BY rowid').fetchall()
    for (payload,) in saved:
        run = json.loads(payload)
        result = {key: run.get(key) for key in ('run_id', 'job_id', 'status', 'failure_code',
                                               'created_at', 'prompt_version', 'model')}
        result['replay_parser_version'] = PROMPT_VERSION
        raw = run.get('raw_response_text')
        if not isinstance(raw, str):
            result['replay_status'] = 'not_replayed_no_saved_response'
            rows.append(result)
            continue
        result['raw_response_sha256'] = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        result['source_sha256'] = run['input_snapshot'].get('english_sha256')
        additions = []
        try:
            content, _ = parse_response(
                httpx.Response(run.get('metadata', {}).get('http_status', 200), content=raw.encode('utf-8')),
                run['input_snapshot']['english_text'], derived_details=additions)
            result.update(replay_status='validated', derived_missing_details=additions,
                          item_count=sum(len(getattr(content, key)) for key in type(content).model_fields))
        except ValidationError as exc:
            result.update(replay_status='failed', replay_failure_code='schema_invalid',
                          issues=[{'location': list(error['loc']), 'type': error['type']}
                                  for error in exc.errors()])
        except ExtractionError as exc:
            result.update(replay_status='failed', replay_failure_code=str(exc))
        except (KeyError, TypeError, ValueError):
            result.update(replay_status='failed', replay_failure_code='saved_artifact_invalid')
        rows.append(result)
    return {'parser_version': PROMPT_VERSION, 'new_api_requests': 0,
            'database_modified': False, 'semantic_accuracy_verified': False,
            'saved_run_count': len(rows), 'replay_counts': dict(Counter(r['replay_status'] for r in rows)),
            'runs': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=ROOT/'data/main_app/jobs.sqlite3')
    parser.add_argument('--output-dir', type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit(args.db)
    except (OSError, sqlite3.Error):
        parser.exit(1, 'Could not read the saved clinical runs. Check --db points to this laptop\'s jobs.sqlite3.\n')
    directory = args.output_dir or ROOT/'outputs/clinical-validation-audit'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    directory.mkdir(parents=True, exist_ok=True)
    (directory/'diagnostics.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    lines = ['# Saved clinical extraction response replay', '',
             'Offline mechanical validation only. No API request, database write, approval or semantic accuracy claim.', '',
             f"Parser: {PROMPT_VERSION}. Saved runs: {report['saved_run_count']}.", '',
             '| Run | Saved version | Original status/code | Replay status/code | Added flag count |',
             '|---|---|---|---|---:|']
    for run in report['runs']:
        count = sum(len(item['fields']) for item in run.get('derived_missing_details', []))
        lines.append(f"| {run['run_id']} | {run['prompt_version']} | {run['status']} / {run['failure_code'] or '-'} | {run['replay_status']} / {run.get('replay_failure_code', '-')} | {count} |")
    lines += ['', 'Historical v1/v2 failures can remain invalid for unrelated evidence issues. Replayed drafts have not been inserted into the application. Raw responses and approved inputs remain in the original local database. Diagnostics contain identifiers and validation metadata, not consultation text.']
    (directory/'REPORT.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps({'saved_run_count': report['saved_run_count'], 'replay_counts': report['replay_counts'],
                      'new_api_requests': 0, 'output_directory': str(directory.resolve())}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
