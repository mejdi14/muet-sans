# Muet Sans — Session Handoff

## Current State
- **Release candidate v0.3.0** is complete, tested, and committed locally on `main` (not pushed externally, awaiting user approval).
- Deliverables:
  - `dist/MuetSans-Regular.ttf` (188 KB) & `dist/MuetSans-Regular.woff2` (70.9 KB)
  - `site/` — self-contained static interactive showcase website using the real compiled `.woff2`
  - `scripts/` — fully reproducible pipeline (`fetch_assets.py` -> `process_french_data.py` -> `build_font.py` -> `evaluate_lexique.py`)
  - `tests/test_font.py` — automated SFNT, kerning, incremental-shaping, CoreText parity, gold linguistic, and latency suite

## Future Ideas (Post-v0.3.0)
- Add Medium / Bold / Italic weights (`MuetSans-Medium`, `MuetSans-Bold`, `MuetSans-Italic`) by running `scripts/build_font.py` over the corresponding Geist weights.
- Optional Stylistic Set (`ss01`) for learners who want optional liaison or `u`-in-`qu`/`gu` modes.
- Live Safari & Firefox visual pixel-probe CI checks alongside existing HarfBuzz/CoreText/Chromium verification.
