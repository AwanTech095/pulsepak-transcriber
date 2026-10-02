import json
import sys
import zipfile
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from seamless_experiment import chunks, infer, read_input


class FakeTensor:
    def is_floating_point(self):
        return True

    def to(self, *args, **kwargs):
        return self


class FakeProcessor:
    def audio(self, **kwargs):
        return {"input_features": FakeTensor()}

    __call__ = audio

    def batch_decode(self, tokens, **kwargs):
        return [tokens]


class FakeModel:
    device = "cuda:0"
    dtype = "float16"

    def __init__(self):
        self.targets = []

    def generate(self, **kwargs):
        self.targets.append(kwargs["tgt_lang"])
        return kwargs["tgt_lang"]


class FakeTorch:
    inference_mode = nullcontext


def test_all_windows_receive_both_tasks_with_language_codes():
    audio = np.zeros(16000 * 40 + 1, dtype=np.float32)
    model = FakeModel()
    output = infer(audio, "pa", FakeProcessor(), model, FakeTorch())
    assert model.targets == ["pan", "eng"] * 3
    for task in ("transcription", "translation"):
        segments = output[task]["segments"]
        assert segments[0]["start"] == 0
        assert segments[-1]["end"] == len(audio) / 16000
        assert all(left["end"] == right["start"] for left, right in zip(segments, segments[1:]))
    assert output["translation"]["text"] == "eng eng eng"


def test_auto_language_job_zip_is_rejected(tmp_path):
    audio = b"test recording"
    import hashlib
    manifest = {"schema_version": 1, "job_id": str(uuid4()), "audio_file": "audio.wav",
                "audio_sha256": hashlib.sha256(audio).hexdigest(), "language": None}
    bundle = tmp_path / "job.zip"
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr("job.json", json.dumps(manifest))
        archive.writestr("audio.wav", audio)
    with pytest.raises(ValueError, match="explicit language"):
        read_input(bundle, "pa")
