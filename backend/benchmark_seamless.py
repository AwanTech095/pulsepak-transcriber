
import argparse
import json
import time
from pathlib import Path

import av
import numpy as np
import torch
from transformers import AutoProcessor, SeamlessM4Tv2Model


# ============================================================
# PulsePak - SeamlessM4T v2 Large Benchmark
# ============================================================

MODEL_ID = "facebook/seamless-m4t-v2-large"
SAMPLE_RATE = 16000

LANGUAGES = {
    "urdu": "urd",
    "punjabi": "pan",
    "english": "eng",
}


# ============================================================
# Audio loading
# Supports M4A, WAV, MP3, FLAC, and other PyAV-supported formats
# Converts audio to 16 kHz, mono, float32
# ============================================================

def load_audio_mono_16k(audio_path: Path) -> np.ndarray:
    """Decode and resample an audio file using PyAV."""

    chunks = []

    with av.open(str(audio_path)) as container:
        if not container.streams.audio:
            raise ValueError(f"No audio stream found: {audio_path}")

        stream = container.streams.audio[0]

        resampler = av.AudioResampler(
            format="fltp",
            layout="mono",
            rate=SAMPLE_RATE,
        )

        for frame in container.decode(stream):
            resampled_frames = resampler.resample(frame)

            if resampled_frames is None:
                continue

            if not isinstance(resampled_frames, list):
                resampled_frames = [resampled_frames]

            for resampled_frame in resampled_frames:
                chunks.append(
                    resampled_frame.to_ndarray().reshape(-1)
                )

        # Flush remaining samples from the resampler.
        remaining_frames = resampler.resample(None)

        if remaining_frames is not None:
            if not isinstance(remaining_frames, list):
                remaining_frames = [remaining_frames]

            for resampled_frame in remaining_frames:
                chunks.append(
                    resampled_frame.to_ndarray().reshape(-1)
                )

    if not chunks:
        raise ValueError(
            f"No audio samples could be decoded: {audio_path}"
        )

    audio = np.concatenate(chunks).astype(np.float32)

    if not np.isfinite(audio).all():
        raise ValueError("Audio contains invalid numeric samples.")

    return audio


# ============================================================
# Output decoding
# ============================================================

def decode_generated_text(processor, generated) -> str:
    """Extract generated text tokens and decode them safely."""

    # Some Transformers versions return a tuple.
    if isinstance(generated, tuple):
        generated = generated[0]

    # Some generation APIs return an object with sequences.
    if hasattr(generated, "sequences"):
        generated = generated.sequences

    if not isinstance(generated, torch.Tensor):
        generated = torch.as_tensor(generated)

    # Expected shapes are [batch, sequence] or occasionally
    # [batch, candidate, sequence].
    if generated.ndim == 3:
        token_ids = generated[0, 0]
    elif generated.ndim == 2:
        token_ids = generated[0]
    elif generated.ndim == 1:
        token_ids = generated
    else:
        raise ValueError(
            f"Unexpected generated-token shape: {tuple(generated.shape)}"
        )

    token_ids = token_ids.detach().cpu().tolist()

    return processor.decode(
        token_ids,
        skip_special_tokens=True,
    ).strip()


# ============================================================
# Main benchmark
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Benchmark SeamlessM4T v2 Large with PulsePak audio."
    )

    parser.add_argument(
        "audio",
        type=Path,
        help="Path to the input audio file.",
    )

    parser.add_argument(
        "--language",
        choices=LANGUAGES.keys(),
        default="urdu",
        help="Target language for generated text.",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs/seamless"),
        help="Directory where benchmark JSON results are saved.",
    )

    args = parser.parse_args()

    audio_path = args.audio.resolve()

    if not audio_path.is_file():
        parser.error(f"Audio file not found: {audio_path}")

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    print("=" * 60)
    print("PulsePak | SeamlessM4T v2 Large")
    print("=" * 60)
    print(f"Audio: {audio_path}")
    print(f"Device: {device}")

    if device.type == "cuda":
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    else:
        print("WARNING: CUDA is unavailable; running on CPU.")

    # --------------------------------------------------------
    # Load processor and model
    # --------------------------------------------------------

    print("\nLoading processor...")

    processor = AutoProcessor.from_pretrained(MODEL_ID)

    print("Loading model...")

    model_load_start = time.perf_counter()

    model_kwargs = {}

    if device.type == "cuda":
        model_kwargs["torch_dtype"] = torch.float16

    model = SeamlessM4Tv2Model.from_pretrained(
        MODEL_ID,
        **model_kwargs,
    )

    model = model.to(device)
    model.eval()

    model_load_seconds = time.perf_counter() - model_load_start

    print(f"Model loaded in {model_load_seconds:.2f} seconds.")

    # --------------------------------------------------------
    # Decode audio
    # --------------------------------------------------------

    print("\nLoading audio...")

    audio_start = time.perf_counter()
    audio = load_audio_mono_16k(audio_path)
    audio_loading_seconds = time.perf_counter() - audio_start

    duration_seconds = len(audio) / SAMPLE_RATE

    print(f"Audio duration: {duration_seconds:.2f} seconds")
    print(f"Audio loading time: {audio_loading_seconds:.2f} seconds")

    if duration_seconds <= 0:
        raise ValueError("The input audio is empty.")


    # --------------------------------------------------------
    # Chunked inference to prevent CUDA out-of-memory errors
    # --------------------------------------------------------

    target_language = LANGUAGES[args.language]

    # Start with 15-second chunks to reduce GPU memory usage.
    chunk_seconds = 15
    chunk_samples = chunk_seconds * SAMPLE_RATE

    audio_chunks = [
        audio[start:start + chunk_samples]
        for start in range(0, len(audio), chunk_samples)
    ]

    print(f"\nTarget language: {args.language}")
    print(f"Chunk duration: {chunk_seconds} seconds")
    print(f"Total chunks: {len(audio_chunks)}")
    print("Running chunk-by-chunk inference...")

    if device.type == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    inference_start = time.perf_counter()
    transcript_parts = []

    try:
        with torch.inference_mode():
            for index, audio_chunk in enumerate(audio_chunks, start=1):
                print(
                    f"\nProcessing chunk {index}/{len(audio_chunks)} "
                    f"({len(audio_chunk) / SAMPLE_RATE:.1f} seconds)"
                )

                inputs = processor(
                    audio=audio_chunk,
                    sampling_rate=SAMPLE_RATE,
                    return_tensors="pt",
                )

                inputs = {
                    key: value.to(device)
                    if isinstance(value, torch.Tensor)
                    else value
                    for key, value in inputs.items()
                }

                generated = model.generate(
                    **inputs,
                    tgt_lang=target_language,
                    generate_speech=False,
                )

                chunk_text = decode_generated_text(
                    processor,
                    generated,
                )

                transcript_parts.append(chunk_text)

                print(
                    f"Chunk {index} output: "
                    f"{chunk_text[:200] or '[No text generated]'}"
                )

                del inputs, generated

                if device.type == "cuda":
                    torch.cuda.empty_cache()

    except torch.cuda.OutOfMemoryError:
        if device.type == "cuda":
            torch.cuda.empty_cache()

        raise RuntimeError(
            "GPU memory ran out while processing an audio chunk. "
            "Try reducing chunk_seconds from 15 to 10, close other "
            "GPU-intensive applications, and run the script again."
        ) from None

    if device.type == "cuda":
        torch.cuda.synchronize()

    inference_seconds = time.perf_counter() - inference_start

    transcript = " ".join(
        part.strip()
        for part in transcript_parts
        if part.strip()
    )

    real_time_factor = (
        inference_seconds / duration_seconds
        if duration_seconds > 0
        else None
    )

    peak_gpu_memory_mb = None

    if device.type == "cuda":
        peak_gpu_memory_mb = round(
            torch.cuda.max_memory_allocated() / (1024 ** 2),
            2,
        )


    # --------------------------------------------------------
    # Save results
    # --------------------------------------------------------

    args.output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = time.strftime("%Y%m%d_%H%M%S")

    output_file = args.output_dir / (
        f"{audio_path.stem}_{args.language}_{timestamp}.json"
    )

    results = {
        "model": MODEL_ID,
        "audio_file": str(audio_path),
        "target_language": args.language,
        "target_language_code": target_language,
        "audio_sample_rate": SAMPLE_RATE,
        "audio_duration_seconds": round(duration_seconds, 2),
        "audio_loading_seconds": round(audio_loading_seconds, 2),
        "model_load_seconds": round(model_load_seconds, 2),
        "inference_seconds": round(inference_seconds, 2),
        "real_time_factor": round(real_time_factor, 4),
        "device": str(device),
        "gpu_name": (
            torch.cuda.get_device_name(0)
            if device.type == "cuda"
            else None
        ),
        "peak_gpu_memory_mb": peak_gpu_memory_mb,
        "generated_text": transcript,
        "note": (
            "SeamlessM4T is a multilingual translation model. "
            "The target language setting does not guarantee a faithful "
            "verbatim transcript in the original spoken language."
        ),
    }

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=2, ensure_ascii=False)

    # --------------------------------------------------------
    # Display results
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("GENERATED TEXT")
    print("=" * 60)
    print(transcript if transcript else "[No text generated]")

    print("\n" + "=" * 60)
    print("BENCHMARK RESULTS")
    print("=" * 60)
    print(f"Audio duration:       {duration_seconds:.2f} seconds")
    print(f"Model loading:        {model_load_seconds:.2f} seconds")
    print(f"Inference:            {inference_seconds:.2f} seconds")
    print(f"Real-time factor:     {real_time_factor:.4f}")

    if peak_gpu_memory_mb is not None:
        print(f"Peak GPU memory:      {peak_gpu_memory_mb:.2f} MB")

    print(f"\nResults saved to: {output_file.resolve()}")


if __name__ == "__main__":
    main()
