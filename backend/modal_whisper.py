"""Modal deployment wrapper; import does not deploy or launch GPU inference."""

from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
app = modal.App("pulsepak-whisper")


def download_weights():
    from faster_whisper.utils import download_model

    download_model("large-v3-turbo", output_dir="/models/turbo")


image = (
    modal.Image.from_registry("nvidia/cuda:12.3.2-cudnn9-runtime-ubuntu22.04", add_python="3.12")
    .pip_install_from_requirements(str(ROOT / "requirements-service.txt"))
    .run_function(download_weights)
    .env({"WHISPER_MODEL_PATH": "/models/turbo", "WHISPER_DEVICE": "cuda", "WHISPER_COMPUTE_TYPE": "float16"})
    .add_local_dir(str(ROOT / "whisper_service"), remote_path="/root/whisper_service")
)


@app.function(
    image=image,
    gpu="T4",
    cpu=2,
    memory=8192,
    min_containers=0,
    max_containers=1,
    scaledown_window=30,
    timeout=300,
    secrets=[modal.Secret.from_name("pulsepak-whisper", required_keys=["WHISPER_API_TOKEN"])],
)
@modal.concurrent(max_inputs=2)
@modal.asgi_app()
def web():
    from whisper_service.app import create_app

    return create_app()
