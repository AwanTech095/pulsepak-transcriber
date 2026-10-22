import hashlib
import json

import pytest

from review_diarization import build_review, validate_review, validate_segments


def segment(start=0.5, end=1.5, speaker='A', text='fixture'):
    return {'id': 's1', 'start': start, 'end': end, 'speaker': speaker, 'text': text}


@pytest.mark.parametrize('start,end', [(-1, 1), (1, 1), (2, 1), (True, 2), (0, float('nan')), (0, float('inf'))])
def test_invalid_times_are_not_exported(start, end):
    with pytest.raises(ValueError):
        validate_segments({'segments': [segment(start, end)]})


def test_overlap_is_preserved_for_review_not_silently_flattened():
    first = segment(0, 2)
    second = dict(segment(1, 3, 'B'), id='s2')
    result, warnings = validate_segments({'segments': [first, second]})
    assert [x['speaker'] for x in result] == ['A', 'B']
    assert result[1]['start'] == 1
    assert len(warnings) == 1


def test_backwards_times_and_duplicate_ids_are_rejected():
    with pytest.raises(ValueError):
        validate_segments({'segments': [segment(2, 3), dict(segment(0, 1), id='s2')]})
    with pytest.raises(ValueError):
        validate_segments({'segments': [segment(0, 1), segment(2, 3)]})


def test_generated_review_preserves_provider_evidence_and_escapes_untrusted_text(tmp_path):
    response = tmp_path / 'raw-response.json'
    hostile = '</script><img src=x onerror=alert(1)>'
    original = json.dumps({'segments': [segment(text=hostile)]}).encode()
    response.write_bytes(original)
    (tmp_path / 'metadata.json').write_text(json.dumps({'input_filename': 'clip.wav'}))
    source = tmp_path / 'preferred.txt'
    source.write_text('preferred Urdu text', encoding='utf-8')
    run = build_review(response, tmp_path / 'out', source)
    assert response.read_bytes() == original
    assert (run / 'raw-diarization-response.json').read_bytes() == original
    data = json.loads((run / 'segments.json').read_text(encoding='utf-8'))
    assert data['diarization_response_sha256'] == hashlib.sha256(original).hexdigest()
    assert data['expected_audio_filename'] == 'clip.wav'
    assert data['text_alignment_status'] == 'not_performed'
    assert data['speaker_roles_confirmed'] is False
    assert data['segments'][0]['reference_text'] == hostile
    assert data['references']['source']['text'] == 'preferred Urdu text'
    html = (run / 'review.html').read_text(encoding='utf-8')
    assert hostile not in html
    assert '\\u003c/script\\u003e' in html
    assert '__REVIEW_DATA__' not in html


def review_fixture():
    original = {'id': 's1', 'start': 0.5, 'end': 1.5, 'speaker': 'A', 'reference_text': 'fixture'}
    data = {'diarization_response_sha256': 'fixture-hash', 'segments': [original]}
    review = {'diarization_response_sha256': 'fixture-hash', 'audio_selection': {'duration': 3.0},
        'role_mapping': {'A': 'doctor'}, 'segments': [dict(original, speaker_correct=True, timing_correct=False, note='boundary')]}
    return data, review


def test_import_keeps_confirmed_speakers_and_unconfirmed_times():
    data, review = review_fixture()
    assert validate_review(data, review)['segments'][0]['speaker_correct'] is True
    assert validate_review(data, review)['segments'][0]['timing_correct'] is False
    review['segments'][0].update(reviewed_start=0.6, reviewed_end=1.4)
    assert validate_review(data, review)['segments'][0]['end'] == 1.5


@pytest.mark.parametrize('change', ['hash', 'evidence', 'duration', 'reversed', 'out_of_bounds'])
def test_bad_or_stale_review_import_is_rejected(change):
    data, review = review_fixture()
    if change == 'hash': review['diarization_response_sha256'] = 'wrong'
    elif change == 'evidence': review['segments'][0]['speaker'] = 'B'
    elif change == 'duration': review['audio_selection']['duration'] = float('nan')
    elif change == 'reversed': review['segments'][0].update(reviewed_start=2, reviewed_end=1)
    elif change == 'out_of_bounds': review['segments'][0]['reviewed_end'] = 4
    with pytest.raises(ValueError): validate_review(data, review)
