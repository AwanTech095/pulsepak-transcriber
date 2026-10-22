import json

import httpx
import pytest

from check_transcript_alignment import (
    alignment_once, assign_spans, assign_exact_spans, digest, load_inputs, render_review, word_map, write_result,
)
from check_transcript_translation import parse_translation


def turn(sid):
    return {"id": sid, "speaker": "B", "role": "patient", "start": 1, "end": 2,
            "overlap": False, "segment_ids": [sid]}


def row(sid, se, ee, uncertain=False):
    return {"id": sid, "source_end": se, "english_end": ee, "uncertain": uncertain, "note": ""}


def test_exact_unicode_text_whitespace_and_numbers_preserved():
    source = '  عمر؟\r\n\r\nاڑسٹھ سال جی۔  '
    english = 'Age?\n\nSixty-eight years.\n'
    rows = assign_spans(source, english, [turn('a'), turn('b')],
                        {"turns": [row('a', 1, 1), row('b', 4, 3)]})
    assert rows[1]['source'].strip() == 'اڑسٹھ سال جی۔'
    assert rows[1]['english'].strip() == 'Sixty-eight years.'
    assert ''.join(t['source'] for t in rows) == source
    assert ''.join(t['english'] for t in rows) == english


def test_text_does_not_need_matching_paragraph_count():
    rows = assign_spans('one two\n\nthree', 'ایک\nدو تین', [turn('a'), turn('b')],
                        {"turns": [row('a', 1, 1), row('b', 3, 3)]})
    assert rows[0]['source'] == 'one '
    assert rows[1]['source'] == 'two\n\nthree'


@pytest.mark.parametrize('rows', [
    [row('b', 1, 1), row('a', 2, 2)],  # reordered
    [row('a', 1, 1), row('a', 2, 2)],  # duplicate
    [row('a', 2, 1), row('b', 1, 2)],  # backward
    [row('a', 1, 1), row('b', 3, 2)],  # outside text
    [row('a', 1, 1), row('b', 1, 2)],  # missing tail
    [row('a', True, 1), row('b', 2, 2)],
    [row('a', 1, 1)],  # missing turn
    [{**row('a', 1, 1), 'source': 'rewritten'}, row('b', 2, 2)],
])
def test_invalid_model_assignments_rejected(rows):
    with pytest.raises(ValueError):
        assign_spans('one two', 'ایک دو', [turn('a'), turn('b')], {"turns": rows})


def test_empty_and_overlap_always_uncertain():
    turns = [turn('a'), {**turn('b'), 'overlap': True}]
    result = assign_spans('one', 'ایک', turns, {'turns': [row('a', 0, 0), row('b', 1, 1)]})
    assert result[0]['empty_span']
    assert all(t['uncertain'] for t in result)


def test_network_request_text_only_schema_and_no_audio():
    def handler(request):
        data = json.loads(request.content)
        assert data['model'] == 'gpt-4.1-mini'
        assert data['store'] is False
        assert data['response_format']['json_schema']['strict'] is True
        assert request.headers['content-type'] == 'application/json'
        assert 'audio' not in data
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': '{"turns":[]}'}}]})
    result, timing = alignment_once({'turns': [{'id': 'a'}]}, 'instructions', 'fake', httpx.MockTransport(handler))
    assert json.loads(parse_translation(result)) == {'turns': []}
    assert timing['request_seconds'] >= 0


@pytest.mark.parametrize('choice', [
    {'finish_reason': 'length', 'message': {'content': '{}'}},
    {'finish_reason': 'stop', 'message': {'refusal': 'refused', 'content': '{}'}},
])
def test_truncated_or_refused_responses_cannot_be_accepted(choice):
    with pytest.raises(ValueError):
        parse_translation({'choices': [choice]})


def test_changed_snapshot_blocked_before_request(tmp_path):
    fields = [('source-reference.txt', 'source_sha256'), ('english-reference.txt', 'english_sha256'),
              ('request.json', 'request_sha256'), ('prompt.txt', 'prompt_sha256')]
    state = {}
    for name, field in fields:
        (tmp_path / name).write_bytes(b'original')
        state[field] = digest(b'original')
    (tmp_path / 'source-reference.txt').write_bytes(b'changed')
    with pytest.raises(ValueError, match='changed'):
        load_inputs(tmp_path, state)


def test_review_escapes_transcript_and_discloses_unverified_matching(tmp_path):
    rows = [{**turn('a'), 'source': '<script>alert(1)</script>', 'english': 'Sixty-eight years.',
             'uncertain': True, 'alignment_note': '<img src=x>'}]
    state = {'timing': 'reviewed', 'source_sha256': 'source', 'english_sha256': 'english'}
    render_review(tmp_path, rows, state, {})
    page = (tmp_path / 'review.html').read_text(encoding='utf-8')
    assert '<script>alert(1)</script>' not in page
    assert '&lt;script&gt;' in page
    assert 'Labels are proposed, not verified' in page
    assert 'transcript-alignment-review.json' in page


def test_word_indices_include_punctuation_without_rewriting():
    words, bounds = word_map('  68؟\tسال۔\n')
    assert words == [{'index': 0, 'word': '68؟'}, {'index': 1, 'word': 'سال۔'}]
    assert bounds == [0, 6, 11]


def test_invalid_live_result_creates_diagnostic_not_accepted_alignment(tmp_path):
    files = {'source-reference.txt': b'one two', 'english-reference.txt': b'first second',
             'request.json': b'{}', 'prompt.txt': b'instructions'}
    keys = ['source_sha256', 'english_sha256', 'request_sha256', 'prompt_sha256']
    state = {'turns': [turn('a')], 'status': 'request_started'}
    for (filename, data), key in zip(files.items(), keys):
        (tmp_path / filename).write_bytes(data)
        state[key] = digest(data)
    document = {'choices': [{'finish_reason': 'stop', 'message': {
        'content': json.dumps({'turns': [row('a', 1, 1)]})}}]}
    with pytest.raises(ValueError, match='trailing'):
        write_result(tmp_path, state, document)
    assert not (tmp_path / 'assigned-turns.json').exists()
    assert 'Alignment failed validation' in (tmp_path / 'review.html').read_text(encoding='utf-8')
    report = json.loads((tmp_path / 'validation.json').read_text(encoding='utf-8'))
    assert report['unassigned_source_tail'] == 'two'
    assert report['unassigned_english_tail'] == 'second'
    assert report['accepted_alignment_created'] is False
    assert (tmp_path / 'source-reference.txt').read_bytes() == b'one two'


def exact_row(sid, source, english):
    return {'id': sid, 'source_text': source, 'english_text': english, 'uncertain': False, 'note': ''}


def test_exact_selection_preserves_complete_utterances_and_original_newlines():
    source = 'عمر؟\r\n\r\nاڑسٹھ سال جی۔\r\n'
    english = 'How old are you?\r\n\r\nSixty-eight years.\r\n'
    result = assign_exact_spans(source, english, [turn('a'), turn('b')], {'turns': [
        exact_row('a', 'عمر؟', 'How old are you?'),
        exact_row('b', 'اڑسٹھ سال جی۔', 'Sixty-eight years.') ]})
    assert result[1]['source'].strip() == 'اڑسٹھ سال جی۔'
    assert result[1]['english'].strip() == 'Sixty-eight years.'
    assert ''.join(t['source'] for t in result) == source
    assert ''.join(t['english'] for t in result) == english


@pytest.mark.parametrize('source', ['changed two', 'two', 'one one', 'one', 'one two extra'])
def test_exact_selection_rejects_rewrites_omissions_duplicates_or_extra_words(source):
    with pytest.raises(ValueError):
        assign_exact_spans('one two', 'first second', [turn('a')],
                           {'turns': [exact_row('a', source, 'first second')]})


def test_exact_selection_only_ignores_whitespace_not_words():
    result = assign_exact_spans('  one\r\n two ', 'first\tsecond', [turn('a')],
                               {'turns': [exact_row('a', 'one two', 'first second')]})
    assert result[0]['source'] == '  one\r\n two '
    assert result[0]['english'] == 'first\tsecond'
