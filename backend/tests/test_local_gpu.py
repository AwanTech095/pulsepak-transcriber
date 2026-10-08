import ast
import json
from pathlib import Path

from fastapi.testclient import TestClient

from whisper_service.app import create_app
from whisper_service.settings import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_local_notebook_is_executable_without_colab_and_preserves_pipeline():
    notebook = json.loads((ROOT / "notebooks/pipeline_local_gpu.ipynb").read_text(encoding="utf-8"))
    sources = []
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            ast.parse(source)
            sources.append(source)
            assert cell["outputs"] == []
    source = "\n".join(sources)
    assert "google.colab" not in source and "/content/" not in source
    assert "files.download" not in source
    assert 'model_path="large-v3"' in source
    assert "fallback_decision" in source and "local_gpu_whisper" in source


def test_health_reports_selected_model_without_loading_it():
    class Engine:
        loaded = False

    with TestClient(create_app(Settings(token="x" * 32, model_path="large-v3"), Engine())) as client:
        result = client.get("/health", headers={"Authorization": "Bearer " + "x" * 32}).json()
    assert result["model"] == "large-v3"
    assert result["model_loaded"] is False
