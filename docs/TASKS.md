# Muet Sans — Task Tracker

- [x] **T1**: Research prior art (`Silent Letters`, `Geist Mono Highlight`, `ChromaType`, `Readapt`), French pronunciation datasets, OpenType `COLR`/`CPAL`/`GSUB`, and base fonts.
- [x] **T2**: Create reproducible upstream asset fetcher (`scripts/fetch_assets.py`) for Geist Regular TTF, `ipa-dict` (`fr_FR.txt`), `readapt` (`fr.json`), and `Lexique383.tsv` (eval-only).
- [x] **T3**: Build minimal OpenType PoC (`scripts/font_ops.py`, `scripts/poc_build.py`) proving composite `glyf` + `COLR` v0 + `CPAL` v1 + `GPOS` kerning inheritance + `uni202F` + `GSUB` `calt`/`rclt` + `mark_ident_unsafe`.
- [x] **T4**: Process `ipa-dict` + `readapt` (`scripts/process_french_data.py`) to extract verified French silent-letter rules, `h aspiré` prefixes/words, pronounced finals, internal silent letters, 3pl `-ent` verbs/homographs, liaisons, and 298-case gold suite.
- [x] **T5**: Implement full 6-stage OpenType FEA/GSUB compiler (`scripts/generate_fea.py` + `scripts/build_font.py`) producing `dist/MuetSans-Regular.ttf` (188 KB) and `dist/MuetSans-Regular.woff2` (70.9 KB).
- [x] **T6**: Build automated test & evaluation suite (`tests/test_font.py`, `scripts/evaluate_lexique.py`) and refine accuracy to 298/298 gold exact and 99.89% exact / 99.99% precision (100.00% freq-weighted precision) on 10,000 held-out Lexique383 words.
- [x] **T7**: Verify font-size budget, 16-bit `LookupList` headroom (7,743 B free), 0-unit `GPOS` kerning drift, and ~0.27s / 1,000-sentence shaping latency.
- [x] **T8**: Verify cross-shaper parity (298/298 identical between HarfBuzz OT and Apple CoreText) and live Chromium rendering (light/dark palettes, zero-shift split compare, keystroke-by-keystroke `<textarea>` shaping, 375px mobile layout).
- [x] **T9**: Build minimal, editorial interactive showcase website (`site/`) using the real generated `MuetSans-Regular.woff2`.
- [x] **T10**: Write final `README.md`, update all project docs, verify full test suite, and commit release candidate v0.3.0.
- [x] **D1**: Build deterministic 15.5s kinetic typography demo stage (`demo/index.html`, `demo/demo.css`, `demo/demo.js`) using the real compiled `MuetSans-Regular.woff2` with zero JS fading spans (`demo-stage`, `c1805d1`).
- [x] **D2**: Build reproducible 60 fps virtual-clock capture script (`scripts/record_demo.py`, `requirements-demo.txt`) piping headless Playwright PNG frames to `ffmpeg` and generating beat contact sheets (`demo-recorder`, `fdce4df`).
- [x] **D3**: Integrate `demo-stage` and `demo-recorder` onto `demo-video`, polish colophon/caption typography after visual inspection, render final 60 fps 16:9 (`1920x1080`) and 9:16 (`1080x1920`) MP4 masters + contact sheets, gitignore `demo/out/`, and update `README.md` and `docs/`.
