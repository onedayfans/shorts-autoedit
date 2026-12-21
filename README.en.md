# shorts-autoedit

Add **captions, variety-show style text bursts, effects and question cards** to an already-edited vertical short (interview / street interview / talking head). Runs entirely on your own machine: Python + ffmpeg + local speech recognition (whisper.cpp). Free, no upload, no editing software required.

Output: ProRes (to finish in your NLE) or H.264.

> The documentation is written in Traditional Chinese (the method was developed for Taiwanese Mandarin content). The code and `edit.json` format are language-neutral; PRs translating the docs are welcome.

## How it works

```
edited video ─ prep ─ transcribe ─ scan ─ draft ─▶ edit.json ─ check/preview ─ render ─ patch
                                                    ▲
                                  (you, or an AI assistant fed with work/BRIEF.md)
```

The program does the mechanical parts (recognition, timing, drawing, encoding, splicing a revised section back into a previous render). **Deciding what is funny, which word to highlight, where to zoom — that is judgement**, documented in `docs/05-判斷準則.md` and delegated to you or an AI via `docs/06-請AI幫你寫字幕表.md`.

## Quick start

```bash
pip3 install -r requirements.txt && brew install ffmpeg
./scripts/download_font.sh        # Noto Sans TC (OFL)
./aedit doctor
python3 examples/make_demo.py     # synthetic demo clip + ready-made edit.json
./aedit preview examples/demo/edit.json
./aedit render  examples/demo/edit.json
```

Use `PYTHON=/path/to/python ./aedit ...` to pick an interpreter. Tested on macOS (Apple Silicon), Python 3.9, ffmpeg 8.1, whisper.cpp 1.9. Windows/Linux should work (falls back to `prores_ks`) but are untested.

## What it does not do

No cutting, no music/SFX mixing, no colour grading (only a per-shot white-balance nudge), no automatic humour detection.

## Licensing

Code and docs: MIT. Fonts, music, logos and brand assets are **not** included and must be supplied by you — see `docs/10-公開與授權.md`.
