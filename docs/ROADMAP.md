# Muet Sans — Development Roadmap

| Phase | Milestone | Status | Verification |
| --- | --- | --- | --- |
| 1 | Technical research, licensing audit & base font selection | Done | `docs/RESEARCH.md`, `docs/ARCHITECTURE.md` |
| 2 | Minimal OpenType PoC (`GSUB` + `COLR` v0 + `CPAL` v1 + `GPOS`) | Done | `scripts/poc_build.py`, 0 units kerning drift |
| 3 | Upstream French data ingestion & linguistic oracle (`ipa-dict`, `readapt`) | Done | `scripts/fetch_assets.py`, `scripts/process_french_data.py`, `data/curated/*.json` |
| 4 | Silent-letter rule engine, dictionary exception mining & liaison rules | Done | `scripts/generate_fea.py` (6-stage GSUB, 1,569 subtables) |
| 5 | Reproducible TTF & WOFF2 font build pipeline | Done | `scripts/build_font.py` -> `dist/MuetSans-Regular.{ttf,woff2}` |
| 6 | Automated HarfBuzz linguistic evaluation & iterative accuracy refinement | Done | Gold 298/298 (100%); held-out Lexique383 10k: 99.89% exact / 99.99% P (100.00% FW P) |
| 7 | Font-size, GPOS kerning, and shaping performance optimization | Done | 188 KB TTF / 70.9 KB WOFF2, 0 drift, 0.27s / 1,000 sentences |
| 8 | Cross-platform & browser compatibility verification (HarfBuzz, CoreText, Chromium) | Done | 298/298 HarfBuzz vs CoreText parity; Chromium live typing, palettes & mobile verified |
| 9 | Interactive typography-focused showcase website (`site/`) | Done | Live editable `<textarea>`, split compare, 8 examples, themes, downloads, zero JS fading |
| 10 | Documentation, README, licenses, and release candidate verification | Done | `README.md`, `OFL.txt`, `LICENSE`, full test suite passing |
