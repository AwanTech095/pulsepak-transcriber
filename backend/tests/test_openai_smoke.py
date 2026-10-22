import httpx
import pytest

from check_openai_diarization import MODEL, transcribe_once


def test_single_request_uses_diarization_fields_and_preserves_response(tmp_path):
    audio = tmp_path / 'clip.wav'
    audio.write_bytes(b'fixture-audio')
    calls = []
    expected = {'text': 'اردو and English', 'segments': [{'speaker': 'A', 'start': 0, 'end': 1, 'text': 'اردو and English'}]}
    def handler(request):
        calls.append(request)
        body = request.read()
        assert MODEL.encode() in body and b'diarized_json' in body
        assert b'"chunking_strategy"' in body and b'auto' in body
        assert b'"prompt"' not in body and b'"language"' not in body
        assert b'fixture-audio' in body
        return httpx.Response(200, json=expected, headers={'x-request-id': 'fixture-id'})
    result, metadata = transcribe_once(audio, 'fake-test-key', transport=httpx.MockTransport(handler))
    assert result == expected
    assert metadata['request_id'] == 'fixture-id'
    assert metadata['language_hint'] is None
    assert len(calls) == 1


def test_optional_urdu_hint_is_sent_and_recorded(tmp_path):
    audio = tmp_path / 'clip.wav'
    audio.write_bytes(b'fixture')
    calls = []
    def handler(request):
        calls.append(request)
        body = request.read()
        assert b'name="language"\r\n\r\nur\r\n' in body
        assert b'diarized_json' in body and b'auto' in body
        assert b'name="prompt"' not in body
        return httpx.Response(200, json={'text': 'fixture', 'segments': []})
    _, metadata = transcribe_once(audio, 'fake-test-key', language='ur',
        transport=httpx.MockTransport(handler))
    assert metadata['language_hint'] == 'ur'
    assert len(calls) == 1


def test_failed_request_is_not_retried_or_exposed(tmp_path):
    audio = tmp_path / 'clip.wav'; audio.write_bytes(b'fixture')
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={'error': 'private-provider-body'})
    with pytest.raises(RuntimeError, match='HTTP 429') as error:
        transcribe_once(audio, 'fake-test-key', transport=httpx.MockTransport(handler))
    assert len(calls) == 1
    assert 'private-provider-body' not in str(error.value)


def test_bad_request_reports_detail_with_credentials_redacted(tmp_path):
    audio = tmp_path / 'clip.wav'
    audio.write_bytes(b'fixture')
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={'error': {
            'message': 'Invalid audio file. fake-test-key sk-other-secret',
        }})
    with pytest.raises(RuntimeError) as error:
        transcribe_once(audio, 'fake-test-key', transport=httpx.MockTransport(handler))
    assert 'Invalid audio file.' in str(error.value)
    assert 'fake-test-key' not in str(error.value)
    assert 'sk-other-secret' not in str(error.value)
    assert len(calls) == 1
