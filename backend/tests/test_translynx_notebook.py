import ast
import json
from pathlib import Path

import numpy as np
import pytest


def notebook_code():
    path = Path(__file__).resolve().parents[2] / "notebooks/translynx_colab.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


def test_notebook_code_compiles_without_saved_outputs():
    for cell in notebook_code():
        compile(cell, "translynx-cell", "exec")


@pytest.mark.parametrize("seconds", [3.6, 25, 26, 180.5])
def test_chunking_covers_entire_recording_including_tail(seconds):
    code = notebook_code()[3]
    node = next(node for node in ast.parse(code).body if isinstance(node, ast.FunctionDef) and node.name == "transcribe_chunks")
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "chunks", "exec"), scope)
    audio = np.arange(round(seconds * 16000), dtype=np.float32)
    seen = []

    def infer(chunk):
        seen.append(chunk.copy())
        return " پنجاب "

    chunks = scope["transcribe_chunks"](audio, 25, infer)
    np.testing.assert_array_equal(np.concatenate(seen), audio)
    assert chunks[-1]["end"] == len(audio) / 16000
    assert all(len(chunk) <= 25 * 16000 for chunk in seen)
    assert all(chunk["text"] == "پنجاب" for chunk in chunks)
    with pytest.raises(ValueError):
        scope["transcribe_chunks"](audio, 31, infer)


def test_generation_preserves_model_configuration():
    code = notebook_code()[3]
    tree = ast.parse(code)
    node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "infer_chunk")
    calls = [call for call in ast.walk(node) if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "generate"]
    assert len(calls) == 1
    assert len(calls[0].keywords) == 1 and calls[0].keywords[0].arg is None
    assert 'language="pa"' not in code and 'task="translate"' not in code
