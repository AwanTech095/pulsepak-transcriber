# SeamlessM4T v2 Large comparison on Colab

Open `notebooks/seamless_colab.ipynb` in a GPU Colab session and run cells 1–5. Upload one of the **same spoken recordings** used with Whisper. Set `language` to `pa`, `ur`, or `en` in cell 3 for a direct upload. A PulsePak job ZIP uses its stored hint; ZIPs with `auto` are rejected because this experiment requires a known source language.

Cell 4 prints the original-language transcript and direct English speech translation. Cell 5 downloads separate original/English TXT files and combined JSON. Run cells 3–5 for each additional recording in the same GPU session. Save outputs before disconnecting. Outputs are marked for human review and are not wired to the app importer.

The translation uses the model's `tgt_lang="eng"`; it has no instruction prompt. The original pass uses `tgt_lang="pan"`, `"urd"`, or `"eng"`. Both passes process the audio. Consecutive 20-second windows cover the whole recording, but their boundaries can cut words or context and are **not** speech timestamps. The official model language table associates Punjabi text with Gurmukhi and Urdu with Arabic script. Shahmukhi performance, Pakistani dialect accuracy, and English meaning must be checked on real recordings.

The notebook has been generated and syntax checked locally. No model weights were downloaded and no real Seamless inference has been run here. The first Colab test should use a short spoken clip, then compare its original and English outputs with Whisper + Qwen and a human reference. Record missing words, negation, names, numbers, script, and runtime. Use permitted public audio; the model weights use CC-BY-NC 4.0.

Regenerate after editing `backend/seamless_experiment.py` or the builder:

```powershell
.\backend\.venv\Scripts\python.exe backend\build_seamless_notebook.py
```

Sources: [Meta model card](https://huggingface.co/facebook/seamless-m4t-v2-large) and [Transformers SeamlessM4T v2 documentation](https://huggingface.co/docs/transformers/model_doc/seamless_m4t_v2).
