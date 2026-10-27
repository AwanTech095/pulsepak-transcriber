"""Transcribe local recordings with Whisper turbo, then translate the text with Qwen."""

import argparse
import gc
import sys
from pathlib import Path

from text_translation import (
    MODEL_ID, bilingual_translation_messages_for, romanization_messages_for,
    review_flags, split_text,
)
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECORDINGS = tuple(ROOT / "recordings" / f"dummy_rec{i}.mp4" for i in (1, 2, 3))
DEFAULT_OUTPUT = ROOT / "outputs" / "dummy-turbo-qwen"
SOURCE_LANGUAGES = ("Punjabi mixed with Urdu and English", "Pakistani Punjabi", "Urdu")


def generate_reply(messages, tokenizer, model):
    import torch

    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, return_tensors="pt", truncation=False).to("cuda")
    if inputs.input_ids.shape[-1] > 2048:
        raise ValueError("Qwen prompt exceeds 2048 tokens; reduce the chunk size.")
    max_new_tokens = 768
    with torch.inference_mode():
        output = model.generate(
            **inputs, max_new_tokens=max_new_tokens,
            do_sample=False, pad_token_id=tokenizer.eos_token_id,
        )
    generated = output[0, inputs.input_ids.shape[-1]:]
    text = tokenizer.decode(generated, skip_special_tokens=True).strip()
    eos_ids = model.generation_config.eos_token_id
    eos_ids = eos_ids if isinstance(eos_ids, list) else [eos_ids]
    truncated = len(generated) >= max_new_tokens and generated[-1].item() not in eos_ids
    return text, review_flags(text, truncated)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="*", type=Path, default=DEFAULT_RECORDINGS,
                        help="Input MP4/audio files; defaults to dummy_rec1, rec2, rec3 MP4")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source-language", choices=SOURCE_LANGUAGES,
                        default=SOURCE_LANGUAGES[0], help="Description for Qwen translation")
    parser.add_argument("--translate-only", action="store_true",
                        help="Reuse existing .urdu.txt files for Romanization and translation")
    args = parser.parse_args(argv)

    recordings = [path.resolve() for path in args.recordings]
    if len({path.stem for path in recordings}) != len(recordings):
        parser.error("Recording filenames must have different stems to avoid overwriting outputs.")
    if not args.translate_only:
        for path in recordings:
            if not path.is_file() or not 0 < path.stat().st_size <= 25_000_000:
                parser.error(f"Missing, empty, or over 25 MB: {path}")

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not args.translate_only:
        engine = WhisperEngine(Settings(
            token="manual-not-a-server-" + "x" * 32,
            model_path="large-v3-turbo", task="transcribe", max_audio_seconds=3600,
            compute_type="float16", original_audio_input=True, temperature=None,
        ))
        try:
            for path in recordings:
                print(f"Transcribing {path.name} with Whisper large-v3-turbo (ur hint)...", flush=True)
                result = engine.transcribe(path, "ur")
                if not result["text"].strip():
                    raise RuntimeError(f"No speech transcribed from {path.name}; check the audio.")
                target = output_dir / f"{path.stem}.urdu.txt"
                target.write_text(result["text"], encoding="utf-8")
                print(f"Saved {target} ({result['timings']['transcription_seconds']} s)", flush=True)
        finally:
            engine.model = None
            del engine
            gc.collect()

    transcripts = [output_dir / f"{path.stem}.urdu.txt" for path in recordings]
    for path in transcripts:
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            raise FileNotFoundError(f"Missing transcript: {path}. Run without --translate-only first.")

    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA PyTorch is unavailable in this Python environment.")
    from transformers import AutoModelForCausalLM, AutoTokenizer

    print(f"Loading {MODEL_ID} on {torch.cuda.get_device_name(0)}...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID, torch_dtype=torch.float16, device_map={"": 0},
        use_safetensors=True, trust_remote_code=False,
    ).eval()
    try:
        for source in transcripts:
            chunks = split_text(source.read_text(encoding="utf-8"), tokenizer, max_tokens=512)
            roman_parts = []
            english_parts = []
            flags = set()
            for number, chunk in enumerate(chunks, 1):
                if not chunk.strip():
                    roman_parts.append("")
                    english_parts.append("")
                    continue
                roman, roman_flags = generate_reply(
                    romanization_messages_for(chunk, args.source_language), tokenizer, model)
                if not roman:
                    raise RuntimeError(f"Qwen returned empty Roman text for {source.name} chunk {number}")
                english, chunk_flags = generate_reply(
                    bilingual_translation_messages_for(chunk, roman, args.source_language),
                    tokenizer, model)
                roman_parts.append(roman)
                english_parts.append(english)
                flags.update(flag for flag in roman_flags if flag != "human_review_required")
                flags.update(flag for flag in chunk_flags if flag != "human_review_required")
                print(f"{source.name}: romanized and translated chunk {number}/{len(chunks)}", flush=True)
            roman_text = "\n".join(roman_parts)
            english_text = "\n".join(english_parts)
            if not roman_text.strip() or not english_text.strip():
                raise RuntimeError(f"Qwen returned empty Roman or English text for {source.name}")
            roman_target = output_dir / source.name.replace(".urdu.txt", ".roman.txt")
            english_target = output_dir / source.name.replace(".urdu.txt", ".english-roman-aided.txt")
            roman_target.write_text(roman_text, encoding="utf-8")
            english_target.write_text(english_text, encoding="utf-8")
            print(f"Saved {roman_target} and {english_target}", flush=True)
            if flags:
                print(f"Review flags for {source.name}: {', '.join(sorted(flags))}", flush=True)
    finally:
        del model, tokenizer
        gc.collect()
        torch.cuda.empty_cache()

    print(f"Done: {len(recordings)} Urdu/Roman/English sets in {output_dir}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        raise
