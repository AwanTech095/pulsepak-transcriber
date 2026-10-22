from html.parser import HTMLParser
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from main_app.app import create_app
from main_app.exports import text_export
from main_app.reviews import Reviews
from test_main_app import StubProvider
from test_versioned_review import approve, payload, seed
from transcriber.store import Store


class TranscriptParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections = []
        self.active = False
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == 'div' and ('class', 'transcript') in attrs:
            assert ('dir', 'auto') in attrs
            self.active = True
            self.sections.append('')

    def handle_endtag(self, tag):
        if tag == 'div':
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.sections[-1] += data


def test_draft_txt_contains_exact_saved_unicode_text_and_revision_metadata(tmp_path):
    original = seed(tmp_path)
    source = 'السلام علیکم۔ Urology department\n\nتوہاڈی عمر؟\nاڑسٹھ سال۔'
    english = 'Peace be upon you. Urology department\n\nYour age?\nSixty-eight years.'
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        saved = client.put(url + '/review', json=payload(initial, source, english)).json()
        before = client.get(url + '/revisions').json()
        response = client.get(url + '/export.txt', params={'revision': 2, 'base_version': saved['review_version']})
        assert response.status_code == 200
        assert response.content.startswith(b'\xef\xbb\xbf')
        document = response.content.decode('utf-8-sig')
        assert 'Exported revision: 2\n' in document
        assert 'Status at export: DRAFT - not approved' in document
        assert document.split('Original transcript\n\n', 1)[1] == source + '\n\nEnglish translation\n\n' + english + '\n'
        assert 'r2-draft.txt' in response.headers['content-disposition']
        assert response.headers['cache-control'] == 'no-store'
        assert 'charset=utf-8' in response.headers['content-type']
        assert client.get(url).json()['result'] == original['result']
        assert client.get(url + '/revisions').json() == before


def test_approved_and_superseded_exports_never_claim_old_revision_is_current_approval(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        saved = client.put(url + '/review', json=payload(initial)).json()
        approved = approve(client, saved).json()
        current = client.get(url + '/export.txt').text
        assert 'Status at export: APPROVED - current saved revision' in current
        assert approved['approved_at'] in current
        later = client.put(url + '/review', json=payload(approved, english='Newest English')).json()
        historical = client.get(url + '/export.txt', params={'revision': 2}).text
        assert 'SUPERSEDED - previously approved; not the current approved revision' in historical
        assert 'Approval invalidated at (UTC)' in historical
        assert 'Current saved revision: 3' in historical
        assert 'Corrected text' in historical and 'Newest English' not in historical
        latest = client.get(url + '/export.txt').text
        assert 'Exported revision: 3' in latest and 'DRAFT - not approved' in latest
        assert 'Newest English' in latest
        first = client.get(url + '/export.txt', params={'revision': 1}).text
        assert 'SUPERSEDED DRAFT - not approved' in first
        assert 'Local review approval recorded' not in first
        assert client.get(url).json() == later


@pytest.mark.parametrize('format', ['txt', 'html'])
def test_stale_export_returns_conflict_instead_of_exporting_a_different_review(tmp_path, format):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        client.put(url + '/review', json=payload(initial))
        result = client.get(url + '/export.' + format, params={'revision': 1, 'base_version': initial['review_version']})
        assert result.status_code == 409
        assert 'content-disposition' not in result.headers


def test_html_preserves_text_paragraphs_bidi_and_escapes_content(tmp_path):
    original = seed(tmp_path)
    source = 'گردے / Urology\n\n<script>alert("x")</script> & توہاڈی\n  indented '
    english = 'Some <img src=x onerror=alert(1)> text & "quotes"\n\nSecond paragraph.'
    original['filename'] = '<script>filename</script>.wav'
    Store(tmp_path).save(original)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        saved = client.put(url + '/review', json=payload(initial, source, english)).json()
        response = client.get(url + '/export.html', params={'revision': saved['current_revision']})
        assert response.status_code == 200
        parser = TranscriptParser()
        parser.feed(response.text)
        assert parser.sections == [source, english]
        assert 'script' not in parser.tags and 'img' not in parser.tags
        assert '<meta charset="utf-8">' in response.text
        assert 'unicode-bidi:plaintext' in response.text and 'white-space:pre-wrap' in response.text
        assert response.headers['content-security-policy'].startswith("default-src 'none'")
        assert 'r2-draft.html' in response.headers['content-disposition']


@pytest.mark.parametrize('query,status', [({'revision': 900}, 404), ({'revision': 0}, 422),
                                          ({'revision': 'no'}, 422), ({'base_version': 0}, 422)])
def test_invalid_or_unknown_revision_is_not_silently_replaced(tmp_path, query, status):
    original = seed(tmp_path)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        response = client.get(f"/api/jobs/{original['id']}/export.txt", params=query)
        assert response.status_code == status


def test_missing_and_incomplete_jobs_are_not_exported(tmp_path):
    original = seed(tmp_path, status='failed')
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert client.get(f"/api/jobs/{original['id']}/export.txt").status_code == 409
        assert client.get(f'/api/jobs/{uuid4()}/export.html').status_code == 404


def test_export_remains_consistent_if_another_save_occurs_during_render(tmp_path, monkeypatch):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    service = Reviews(Store(tmp_path))
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        approved = approve(client, initial).json()
        def render_after_another_save(snapshot):
            service.save(original['id'], approved['review_version'], 'New source', 'New English')
            return text_export(snapshot)
        monkeypatch.setattr('main_app.app.text_export', render_after_another_save)
        document = client.get(url + '/export.txt', params={'revision': 1, 'base_version': approved['review_version']}).text
        assert 'Exported revision: 1' in document and 'Current saved revision: 1' in document
        assert 'Status at export: APPROVED - current saved revision' in document
        assert 'New source' not in document
        assert client.get(url).json()['current_revision'] == 2


def test_snapshot_source_not_mutable_job_fields_and_history_survives_restart(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        saved = client.put(url + '/review', json=payload(initial)).json()
        approve(client, saved)
    # Simulates a stray legacy writer; immutable revision is authoritative for export.
    store = Store(tmp_path)
    job = store.get(original['id'])
    job['corrected_english'] = 'stray mutable text'
    store.save(job)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        document = client.get(url + '/export.txt', params={'revision': 2}).text
        assert 'Corrected text' in document and 'stray mutable text' not in document
        assert 'APPROVED - current saved revision' in document
