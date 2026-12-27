# Muet Sans — Progress Log

## 2026-12-27 — v0.3.0 Release Candidate Complete

- **Phase 1 (Research & Architecture)**: Audited `Silent Letters`, `Geist Mono Highlight`, `ChromaType`, `Readapt`, `ipa-dict` (MIT), `Lexique383` (CC BY-SA 4.0, held out for evaluation only), and selected `Geist-Regular.ttf` (SIL OFL 1.1, 126 KB).
- **Phase 2 (PoC)**: Implemented `scripts/font_ops.py` and `scripts/poc_build.py` validating 88 composite `.silent` glyphs, `COLR` v0 + `CPAL` v1 (3 palettes), `U+202F`, `GPOS` PairPos/MarkBasePos inheritance (0 units kerning drift), `GSUB` insertion strictly before `liga`, and `HB_GLYPH_FLAG_UNSAFE_TO_BREAK`.
- **Phase 3–5 (Data & Full GSUB Engine)**: Built `scripts/fetch_assets.py`, `scripts/process_french_data.py`, `scripts/generate_fea.py`, and `scripts/build_font.py`. Compiled `dist/MuetSans-Regular.ttf` (188 KB) and `dist/MuetSans-Regular.woff2` (70.9 KB) with 165 lookups, 1,569 subtables, and 7,743 bytes of 16-bit `LookupList` headroom.
- **Phase 6–7 (Evaluation & Refinement)**: Built `tests/test_font.py` and held-out `scripts/evaluate_lexique.py`. Fixed 1-letter elision (`d'`, `s'`, `t'`), `désh*`/`transh*` silent `h`, `nord-est`, `l'as` vs `tu as`, `est-ce`, pre-`et` liaison blocking, hyphenated verb-pronoun inversion liaisons (`dit-elle`, `est-il`, `vas-y`), and `vingtaine`.
  - **Gold Suite**: **298 / 298 (100.00% exact)**, P=100.00%, R=100.00%, F1=100.00%.
  - **Held-Out Lexique383 (Top 10,000)**: **9,989 / 10,000 (99.89% exact)**, unweighted P=99.99% / R=99.89% / F1=99.94%; frequency-weighted **P=100.00% / R=99.04% / F1=99.52%**.
  - **Latency**: ~0.27s per 1,000 French sentences via HarfBuzz; 0 units kerning drift.
- **Phase 8–9 (Website & Cross-Platform QA)**: Built the French modernist showcase website in `site/` (zero JS fading, live editable `<textarea>`, instant toggle & split compare, 8 curated examples, size slider, Soft/Standard/Ghost fade depths, Light/Dark palettes, downloads, technical docs). Verified:
  - **Apple CoreText vs HarfBuzz OT**: **298 / 298 identical (0 diffs)**.
  - **Chromium (`1280×800` & `375×812`)**: 0 console/network errors, verified COLR/CPAL fading in Light & Dark themes, exact `492px × 117px` zero-shift split compare, live keystroke-by-keystroke `<textarea>` reshaping, and 0 px horizontal overflow on mobile.
- **Phase 10 (Release Prep)**: Completed `README.md`, synced `build_font.py` to `site/fonts/`, added automated CoreText parity test, and verified all unit tests pass.

## 2026-12-27 — 60 fps Video Demo Pipeline & Renders (`demo-video`)

- **D1 (`demo-stage`, `c1805d1`)**: Built the deterministic 15.5s kinetic typography stage (`demo/index.html`, `demo/demo.css`, `demo/demo.js`) showcasing 4 acts (Exhale, Living Context mutations, Plain Text selection + native dark CPAL palette, Editorial Colophon) on single unbroken text nodes driven purely by `MuetSans-Regular.woff2`.
- **D2 (`demo-recorder`, `fdce4df`)**: Built `scripts/record_demo.py` and `requirements-demo.txt` to serve the repo over ephemeral localhost HTTP, step `window.__recordFrame(t)` deterministically in headless Chromium, encode 60 fps H.264 `yuv420p` (`bt709`) MP4s via `ffmpeg`, and emit labeled 11-beat contact sheets.
- **D3 (`demo-video`)**: Merged `demo-stage` and `demo-recorder`, added `demo/out/` to `.gitignore`, inspected draft contact sheets, refined colophon subtitle wrapping (`text-wrap: balance`) and metadata/caption legibility in `demo/demo.css`, rendered and `ffprobe`-verified both 60 fps masters (`muet-sans-demo-1080p.mp4` 1920×1080 518.5 KB, `muet-sans-demo-vertical.mp4` 1080×1920 469.2 KB, 931 frames @ 60 fps, 15.52s) and contact sheets, and updated `README.md` and `docs/`.
