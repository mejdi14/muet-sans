# Muet Sans — Session Handoff

## Current State
- **Release candidate v0.3.0** is complete on `main` (`6a62eb3`), and the **60 fps video demo pipeline** is integrated on branch `demo-video` (pushed to `origin/demo-video`).
- Deliverables:
  - `dist/MuetSans-Regular.ttf` (188 KB) & `dist/MuetSans-Regular.woff2` (70.9 KB)
  - `site/` — self-contained static interactive showcase website using the real compiled `.woff2`
  - `demo/` & `scripts/record_demo.py` — deterministic 16.0s Parisian bistro kinetic typography demo stage and 60 fps virtual-clock H.264 capture script (`requirements-demo.txt`)
  - Local untracked video renders in `demo/out/` (gitignored):
    - `demo/out/muet-sans-demo-1080p.mp4` (1920×1080, 60 fps, H.264 High `yuv420p` `bt709`, 16.02s, 1.12 MB)
    - `demo/out/muet-sans-demo-vertical.mp4` (1080×1920, 60 fps, H.264 High `yuv420p` `bt709`, 16.02s, 1.18 MB)
    - `demo/out/contact-sheet-16x9.png` & `demo/out/contact-sheet-9x16.png` (12 verified key beats each)
  - `scripts/` — fully reproducible pipeline (`fetch_assets.py` -> `process_french_data.py` -> `build_font.py` -> `evaluate_lexique.py`)
  - `tests/test_font.py` — automated SFNT, kerning, incremental-shaping, CoreText parity, gold linguistic, and latency suite

## Future Ideas (Post-v0.3.0)
- Add Medium / Bold / Italic weights (`MuetSans-Medium`, `MuetSans-Bold`, `MuetSans-Italic`) by running `scripts/build_font.py` over the corresponding Geist weights.
- Optional Stylistic Set (`ss01`) for learners who want optional liaison or `u`-in-`qu`/`gu` modes.
- Live Safari & Firefox visual pixel-probe CI checks alongside existing HarfBuzz/CoreText/Chromium verification.
