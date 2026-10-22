import json

import httpx
import pytest

import check_transcript_translation as translation


def response(text='No pain. 5 mg.', finish='stop', refusal=None):
    return {'choices': [{'finish_reason': finish, 'message': {'content': text, 'refusal': refusal}}],
        'usage': {'prompt_tokens': 5000, 'completion_tokens': 1000}}


def test_one_text_request_uses_selected_model_and_preserves_source():
    calls = []
    source = 'درد نہیں۔ ۵ mg۔'
    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body['model'] == 'gpt-4.1-mini'
        assert body['messages'] == [{'role': 'system', 'content': 'fixture prompt'}, {'role': 'user', 'content': source}]
        assert body['store'] is False and body['max_completion_tokens'] == 8000
        assert 'audio' not in body and 'tools' not in body
        return httpx.Response(200, json=response(), headers={'x-request-id': 'fixture-request'})
    document, metadata = translation.translate_once(source, 'fake-key', 'fixture prompt', httpx.MockTransport(handler))
    assert translation.parse_translation(document) == 'No pain. 5 mg.'
    assert metadata['request_id'] == 'fixture-request'
    assert len(calls) == 1


def test_error_is_redacted_and_not_retried():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={'error': {'message': 'Invalid fake-key sk-secret'}})
    with pytest.raises(RuntimeError, match='HTTP 400') as exc:
        translation.translate_once('text', 'fake-key', 'prompt', httpx.MockTransport(handler))
    assert 'fake-key' not in str(exc.value) and 'sk-secret' not in str(exc.value)
    assert len(calls) == 1


@pytest.mark.parametrize('document', [response(finish='length'), response(refusal='refused'), response(''), response(None)])
def test_incomplete_refused_or_empty_results_are_not_accepted(document):
    with pytest.raises(ValueError):
        translation.parse_translation(document)


def test_estimated_cost_uses_actual_counts_and_handles_missing_usage():
    assert translation.usage_cost({'prompt_tokens': 5000, 'completion_tokens': 1000}) == 0.0036
    assert translation.usage_cost(None) is None
    assert translation.usage_cost({'prompt_tokens': -1, 'completion_tokens': 3}) is None


def test_digit_check_is_only_a_review_hint():
    report = translation.review_checks('۵ mg', '5 mg')
    assert report['digit_sequence_matches'] is True
    assert report['semantic_accuracy_verified'] is False
    assert report['human_review_required'] is True
    assert translation.review_checks('5 mg', '10 mg')['digit_sequence_matches'] is False


@pytest.mark.parametrize('finish', ['stop', 'length'])
def test_cli_preserves_source_bytes_and_saves_raw_before_acceptance(tmp_path, monkeypatch, finish):
    source = tmp_path / 'transcript.txt'
    original = 'درد نہیں۔\r\n۵ mg۔'.encode('utf-8')
    source.write_bytes(original)
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-fixture-key')
    monkeypatch.setattr('sys.argv', ['translate', '--transcript', str(source), '--output-dir', str(tmp_path / 'out')])
    monkeypatch.setattr(translation, 'translate_once', lambda *args: (
        response(finish=finish), {'request_seconds': 0, 'request_id': 'fixture-id', 'usage': response()['usage']}))
    assert translation.main() == (0 if finish == 'stop' else 1)
    run = next((tmp_path / 'out').iterdir())
    assert source.read_bytes() == original
    assert (run / 'source-transcript.txt').read_bytes() == original
    assert (run / 'raw-response.json').is_file()
    metadata = json.loads((run / 'metadata.json').read_text(encoding='utf-8'))
    assert metadata['source_sha256'] == translation.sha256(original)
    assert metadata['estimated_cost_usd_uncached'] == 0.0036
    assert metadata['status'] == ('completed' if finish == 'stop' else 'failed')
    assert (run / 'english-transcript.txt').exists() == (finish == 'stop')


def test_dry_run_never_reads_key_or_sends_request(tmp_path, monkeypatch):
    source = tmp_path / 'transcript.txt'
    source.write_text('fixture text', encoding='utf-8')
    monkeypatch.setattr('sys.argv', ['translate', '--transcript', str(source), '--dry-run'])
    def unexpected(*args):
        pytest.fail('Dry run must not read credentials or call the API')
    monkeypatch.setattr(translation.os, 'getenv', unexpected)
    monkeypatch.setattr(translation, 'translate_once', unexpected)
    assert translation.main() == 0
