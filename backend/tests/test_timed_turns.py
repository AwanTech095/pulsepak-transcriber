import json
import hashlib
import wave

import pytest

from check_timed_turns import crop_wav, make_turns, parse_turn_translations
import check_timed_turns as pilot


def item(sid, speaker, start, end):
    return dict(id=sid, speaker=speaker, start=start, end=end, provider_start=start, provider_end=end)


def test_merge_preserves_components_and_intervening_speakers():
    turns = make_turns([item("a", "A", 0, 1), item("b", "A", 1.2, 2),
                        item("c", "B", 2, 3), item("d", "A", 3, 4)], 4)
    assert [t["segment_ids"] for t in turns] == [["a", "b"], ["c"], ["d"]]
    assert (turns[0]["start"], turns[0]["end"]) == (0, 2)


def test_overlap_is_flagged_not_deleted():
    turns = make_turns([item("a", "A", 0, 2), item("b", "B", 1, 3)], 3)
    assert len(turns) == 2 and all(t["overlap"] for t in turns)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, True, 5])
def test_invalid_bounds_rejected(bad):
    with pytest.raises(ValueError):
        make_turns([item("a", "A", bad, 4)], 4)


def response(rows):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"turns": rows})}}]}


@pytest.mark.parametrize("rows", [[{"id": "other", "english": "hello"}],
    [{"id": "a", "english": "hello"}, {"id": "a", "english": "again"}],
    [{"id": "a", "english": ""}]])
def test_translation_rejects_changed_missing_duplicate_empty(rows):
    with pytest.raises(ValueError):
        parse_turn_translations(response(rows), ["a"])


def test_translation_matches_by_id_not_array_order():
    assert parse_turn_translations(response([{"id": "b", "english": "two"},
        {"id": "a", "english": "one"}]), ["a", "b"]) == {"b": "two", "a": "one"}


def test_crop_preserves_exact_pcm_frames(tmp_path):
    audio, clip = tmp_path / "audio.wav", tmp_path / "clip.wav"
    data = bytes(range(100)) * 20
    with wave.open(str(audio), "wb") as writer:
        writer.setparams((1, 2, 1000, 0, "NONE", "not compressed"))
        writer.writeframes(data)
    crop_wav(audio, clip, .2, .6)
    with wave.open(str(clip), "rb") as reader:
        assert reader.getnframes() == 400
        assert reader.readframes(400) == data[400:1200]


def test_checkpoint_resume_never_repeats_successful_requests(tmp_path, monkeypatch):
    (tmp_path / "clips").mkdir()
    (tmp_path / "clips/turn_000.wav").write_bytes(b"test clip")
    for name in ("transcription-prompt.txt", "translation-prompt.txt"):
        (tmp_path / name).write_text("instructions", encoding="utf-8")
    state = {"turns": [{"id": "turn_000", "start": 0, "end": 1, "status": "prepared",
                        "clip_sha256": hashlib.sha256(b"test clip").hexdigest()}]}
    calls = []
    def transcribe(*args):
        calls.append("audio")
        return {"text": "source"}, {}
    def translate(*args):
        calls.append("translation")
        return response([{"id": "turn_000", "english": "English"}]), {}
    monkeypatch.setattr(pilot, "transcribe_once", transcribe)
    monkeypatch.setattr(pilot, "translate_once", translate)
    pilot.run(tmp_path, state, "fake")
    reloaded = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    pilot.run(tmp_path, reloaded, "fake")
    assert calls == ["audio", "translation"]
    assert reloaded["turns"][0]["english"] == "English"


def test_uncertain_request_is_not_automatically_retried(tmp_path, monkeypatch):
    (tmp_path / "clips").mkdir()
    (tmp_path / "clips/turn_000.wav").write_bytes(b"clip")
    state = {"turns": [{"id": "turn_000", "status": "request_started",
                        "clip_sha256": hashlib.sha256(b"clip").hexdigest()}]}
    monkeypatch.setattr(pilot, "transcribe_once", lambda *args: pytest.fail("Must not resend"))
    with pytest.raises(ValueError, match="uncertain/failed"):
        pilot.run(tmp_path, state, "fake")
