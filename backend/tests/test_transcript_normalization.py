import json

import httpx
import pytest

from check_transcript_normalization import (
    GLOSSARY, MODEL, apply_edits, dictionary_edits, parse_suggestions,
    review_suggestions, suggest_once,
)


def test_dictionary_preserves_native_words_numbers_negation_and_existing_english():
    raw = 'نام علی۔ گردے میں درد نہیں۔ Urology ۵ mg، یورالوجی ڈیپارٹمنٹ۔ چیک اپ۔'
    glossary = json.loads(GLOSSARY.read_text(encoding='utf-8'))
    edits = dictionary_edits(raw, glossary)
    formatted = apply_edits(raw, edits)
    assert formatted == 'نام علی۔ گردے میں درد نہیں۔ Urology ۵ mg، Urology department۔ check-up۔'
    assert len(edits) == 3
    # Every unchanged interval survives byte-for-byte as Unicode text.
    for edit in edits:
        assert raw[edit['start']:edit['end']] == edit['original']


def test_longest_match_and_whole_word_boundaries():
    glossary = {'terms': [
        {'english': 'OPD', 'variants': ['او پی ڈی']},
        {'english': 'outpatient', 'variants': ['او پی']},
        {'english': 'department', 'variants': ['ڈیپارٹمنٹ']},
    ]}
    raw = 'او پی ڈی۔ ڈیپارٹمنٹوالا'
    assert apply_edits(raw, dictionary_edits(raw, glossary)) == 'OPD۔ ڈیپارٹمنٹوالا'


@pytest.mark.parametrize('variant', ['نہیں', '۵ ملیگرام', ''])
def test_bad_dictionary_entries_are_rejected(variant):
    with pytest.raises(ValueError):
        dictionary_edits('fixture', {'terms': [{'english': 'bad', 'variants': [variant]}]})


def test_model_suggestions_require_review_and_do_not_rewrite_text():
    raw = 'کمفرٹیبل، گردے میں درد نہیں۔ 5 mg۔'
    payload = {'edits': [
        {'original': 'کمفرٹیبل', 'replacement': 'comfortable', 'reason': 'English spelling'},
        {'original': 'نہیں', 'replacement': 'yes', 'reason': 'bad edit'},
        {'original': '5 mg', 'replacement': 'ten', 'reason': 'bad edit'},
        {'original': 'missing', 'replacement': 'missing', 'reason': 'not in source'},
        {'original': 'گردے', 'replacement': 'kidneys', 'reason': 'native translation'},
    ]}
    reports = review_suggestions(raw, payload)
    assert reports[0]['status'] == 'needs_review'
    assert all(report['status'] == 'rejected' for report in reports[1:4])
    # Structural validation cannot identify every native-language translation.
    # Even a plausible but wrong suggestion remains unapplied and needs review.
    assert reports[4]['status'] == 'needs_review'
    assert raw == 'کمفرٹیبل، گردے میں درد نہیں۔ 5 mg۔'


def test_duplicate_and_ambiguous_suggestions_are_rejected():
    item = {'original': 'ڈیٹیل', 'replacement': 'detail', 'reason': 'English spelling'}
    assert review_suggestions('ڈیٹیل ڈیٹیل', {'edits': [item]})[0]['status'] == 'rejected'
    reports = review_suggestions('ڈیٹیل', {'edits': [item, item]})
    assert [x['status'] for x in reports] == ['needs_review', 'rejected']


def test_stale_or_overlapping_edits_cannot_apply():
    with pytest.raises(ValueError):
        apply_edits('raw', [{'start': 0, 'end': 3, 'original': 'wrong', 'replacement': 'new'}])


def test_request_is_one_text_only_call_with_strict_schema():
    calls = []
    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body['model'] == MODEL
        assert body['store'] is False
        assert body['response_format']['json_schema']['strict'] is True
        assert body['messages'][1]['content'] == 'test transcript'
        assert 'audio' not in body
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop',
            'message': {'content': '{"edits": []}'}}], 'usage': {'total_tokens': 1}})
    document, metadata = suggest_once('test transcript', 'fake-key', 'test prompt', httpx.MockTransport(handler))
    assert parse_suggestions(document) == {'edits': []}
    assert metadata['usage'] == {'total_tokens': 1}
    assert len(calls) == 1


def test_failed_request_is_not_retried_and_does_not_echo_error_body():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={'error': 'secret-provider-body'})
    with pytest.raises(RuntimeError, match='HTTP 429') as exc:
        suggest_once('test', 'fake-key', 'prompt', httpx.MockTransport(handler))
    assert len(calls) == 1 and 'secret-provider-body' not in str(exc.value)


def test_truncated_model_response_is_not_used():
    with pytest.raises(ValueError):
        parse_suggestions({'choices': [{'finish_reason': 'length', 'message': {'content': '{"edits": []}'}}]})


def test_full_cli_saves_dictionary_copy_and_unapplied_model_review(tmp_path, monkeypatch):
    import check_transcript_normalization as workflow
    source = tmp_path / 'transcript.txt'
    raw = 'یورالوجی، کمفرٹیبل۔ درد نہیں 5 mg۔'
    source.write_text(raw, encoding='utf-8')
    calls = []
    def fake_model(text, key, prompt):
        calls.append(text)
        return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({
            'edits': [{'original': 'کمفرٹیبل', 'replacement': 'comfortable', 'reason': 'English spelling'}]
        })}}]}, {'model': MODEL, 'request_seconds': 0, 'usage': {'total_tokens': 1}}
    monkeypatch.setattr(workflow, 'suggest_once', fake_model)
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-fixture-key')
    monkeypatch.setattr('sys.argv', ['workflow', '--transcript', str(source), '--output-dir', str(tmp_path / 'out')])
    assert workflow.main() == 0
    run = next((tmp_path / 'out').iterdir())
    assert source.read_text(encoding='utf-8') == raw
    assert (run / 'raw-transcript.txt').read_text(encoding='utf-8') == raw
    assert (run / 'formatted-transcript.txt').read_text(encoding='utf-8') == 'Urology، کمفرٹیبل۔ درد نہیں 5 mg۔'
    assert json.loads((run / 'model-suggestions.json').read_text(encoding='utf-8'))[0]['status'] == 'needs_review'
    assert json.loads((run / 'metadata.json').read_text(encoding='utf-8'))['model_status'] == 'completed'
    assert len(calls) == 1
