# Local MiniMax Music 3 audio

In **Music Production**, choose **MiniMax Music 3 (local)**, fill the Lyrics and Style fields, set the maximum duration and generate. ACE-Step remains the default. Saved audio preferences are preserved. MiniMax runs as an owned subprocess in its separate environment; there is no ComfyUI server, public listener, API key, download, or shared machine-wide GPU lock.

This integration expects an already provisioned local profile:

- `~/.local/share/music-benchmark/venv/bin/python`
- `~/.local/share/music-benchmark/ComfyUI-v0.46.0`
- `~/.local/share/models/music/minimax-music3-comfy/{text_encoders,diffusion_models,vae}`
- `source-manifest.json` in that model directory, containing the Hugging Face `siblings` entries and their `lfs.sha256` hashes. The worker verifies existing model files against it before generation.

The readiness button reports missing paths rather than installing anything. On the validated desktop these paths and the ROCm runtime are already configured. Installing this source on a different computer does not provision PyTorch, ComfyUI or model weights.

## Validated profile

- ComfyUI v0.46.0, revision `a277b5bf213e8a44fa34817b7770b54f86ef4cea`.
- PyTorch 2.10.0+rocm7.1; Radeon RX 7600 XT 16 GB.
- [Comfy-Org/MiniMax-Music-3](https://huggingface.co/Comfy-Org/MiniMax-Music-3), revision `9e364ccd290a401561091fb441ed19cd7de92550`.
- `text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors`: SHA-256 `010b7416d2336a08c711bc22ee65849c9623069ddb7d89bec011a75699e52014`.
- `diffusion_models/minimax_music3_dit_int8_convrot.safetensors`: SHA-256 `d6b959633e69899f99f3a92d6741c0fe79f26958a30811e50e372ef978b24d5f`.
- `vae/minimax_music3_dav.safetensors`: SHA-256 `2a32155b769be01445fcc2a8663b910fc9e1751e18dc1c3ec528064512d9ef0c`.

Weights total 11.9 GB and are not included. Consult the [upstream MiniMax Community License](https://huggingface.co/MiniMaxAI/MiniMax-Music3/blob/1b525ccb685ae809f33027c51c351eeb5833cf72/LICENSE); the repackaged model-card license label does not replace that upstream license. ComfyUI and its dependencies remain separately installed third-party software.

## Controls and output

Lyrics, section tags and Style are passed without rewriting. Put tempo, meter, key, arrangement and exclusions in Style. MiniMax does not consume the separate Exclude Styles field, ACE numeric timing controls, stems or reference audio. Its native profile uses 30 Euler/simple steps, CFG 1.7 and top-k 50.

**Duration is an upper bound (30–360 seconds), not a promised length.** The installed native encoder can sample EOS early and exposes no minimum-duration control. Real 78-second requests have ended around 20–26 seconds. The app reports the measured output length and warns about shortfalls; it does not pad or retry automatically. Work is limited to 15 minutes, and long requests can time out.

Cancel stops and reaps only the render's process group. Raw WAV/request/timing/log files remain in the private job directory. Normal export checks decoded sample peaks and attenuates only when needed to avoid clipping. Manual songs receive unused automatic filenames; atomic publication handles a concurrent collision without overwriting or regenerating. Explicitly named songs still refuse overwrite.

## Validation

The installed desktop's actual launcher and Generate button produced a 29.989-second MiniMax WAV and a 29.448-second ACE MP3 in isolated offscreen profiles. Both preserved existing output files and exact input text. No playback was performed. The source branch ports only that audio route and its required safety helpers onto the repository base; unrelated uncommitted desktop work is excluded.

Run `python -m unittest discover -s tests -v` locally. The regression suite covers exact text routing, missing-profile errors, child cancellation, failure cleanup, and real FFmpeg atomic filename collisions. Its fixtures contain no user settings, generated songs or weights. GitHub installer workflows are intentionally not invoked for this source-only update.


## Experimental stingers and warm sessions

Short Metal Stinger requests instrumental generation with
approximate targets of 5, 10, 20 or 30 seconds and a maximum
export length of 30 seconds. Overlength raw recordings are
retained rather than cut mid-riff.

Keep MiniMax loaded optionally reuses the owned Linux
worker. Unload MiniMax stops that worker and releases its
resources. The offline tests exercise worker reuse,
cancellation, timeout and completion validation.

These tests do not establish musical quality, absence of
vocals, successful GPU residency or musical endings.
