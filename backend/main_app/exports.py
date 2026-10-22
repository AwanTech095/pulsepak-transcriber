"""UTF-8 exports from a saved transcript revision, without rewriting its text."""

from html import escape


STATUS_LABELS = {
    'approved': 'APPROVED - current saved revision',
    'draft': 'DRAFT - not approved',
    'superseded_approved': 'SUPERSEDED - previously approved; not the current approved revision',
    'superseded_draft': 'SUPERSEDED DRAFT - not approved',
}


def metadata(snapshot):
    fields = [('Recording', snapshot['filename']), ('Recording ID', snapshot['job_id']),
              ('Exported revision', str(snapshot['revision'])),
              ('Current saved revision', str(snapshot['current_revision'])),
              ('Status at export', STATUS_LABELS[snapshot['status']]),
              ('Revision saved at (UTC)', snapshot['saved_at']),
              ('Exported at (UTC)', snapshot['exported_at'])]
    if snapshot['approved_at']:
        fields.append(('Local review approval recorded at (UTC)', snapshot['approved_at']))
    if snapshot['approval_invalidated_at']:
        fields.append(('Approval invalidated at (UTC)', snapshot['approval_invalidated_at']))
    # Metadata stays on its own lines. Transcript whitespace is never normalized.
    return [(key, ' '.join(value.splitlines())) for key, value in fields]


def export_filename(snapshot, extension):
    return f"{snapshot['job_id']}-r{snapshot['revision']}-{snapshot['status']}.{extension}"


def text_export(snapshot):
    header = 'PulsePak Consultation Transcript\n' + '\n'.join(
        f'{key}: {value}' for key, value in metadata(snapshot))
    document = (header + '\n\nOriginal transcript\n\n' + snapshot['original_text']
                + '\n\nEnglish translation\n\n' + snapshot['english_text'] + '\n')
    # BOM lets common Windows editors detect Urdu/English UTF-8 consistently.
    return b'\xef\xbb\xbf' + document.encode('utf-8')


def html_export(snapshot):
    rows = ''.join(f'<dt>{escape(key)}</dt><dd>{escape(value)}</dd>'
                   for key, value in metadata(snapshot))
    return ('''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PulsePak Consultation Transcript</title>
<style>
body{font-family:system-ui,"Segoe UI",Arial,sans-serif;max-width:900px;margin:36px auto;padding:0 24px;color:#173447;line-height:1.7}
h1,h2{line-height:1.3}dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:5px 18px;font-size:.9rem}
dt{font-weight:600}dd{margin:0;overflow-wrap:anywhere}.transcript{white-space:pre-wrap;unicode-bidi:plaintext;overflow-wrap:anywhere;font-size:1.1rem}
section{margin-top:28px;border-top:1px solid #ccd7dc;padding-top:12px}
@media print{body{margin:0;max-width:none;color:#000}h2{break-after:avoid}}
@media(max-width:600px){dl{display:block}dd{margin-bottom:10px}}
</style></head><body><h1>Consultation Transcript</h1><dl>'''
            + rows + '</dl><section><h2>Original transcript</h2><div class="transcript" dir="auto">'
            + escape(snapshot['original_text'])
            + '</div></section><section><h2>English translation</h2><div class="transcript" dir="auto">'
            + escape(snapshot['english_text']) + '</div></section></body></html>').encode('utf-8')
