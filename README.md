# Muet Sans

**Muet Sans** is an open-source French sans-serif OpenType font that automatically fades silent letters while preserving original spelling, copy-paste, text selection, search, and offline rendering with **zero JavaScript**.

```text
Les hommes et les héros parlent beaucoup, mais leurs petits enfants dorment déjà.
→ Les [h]omm[e][s] e[t] le[s] [h]éro[s] parl[e][n][t] beaucou[p], mai[s] leur[s] peti[t][s] enfan[t][s] dorm[e][n][t] déjà.
```

> Inspired by Jiiwon Lee's [Silent Letters](https://studio.jiiwon.com/silent-letters/), Shu Ding's [Geist Mono Highlight](https://geist-mono-highlight.vercel.app/), Paul Irish's [ChromaType](https://github.com/paulirish/chromatype), and the Contentsquare Foundation's [Readapt](https://github.com/ContentSquare/readapt).

---

## Downloads

Pre-built release binaries live in [`dist/`](dist/):

- **Desktop (macOS, Windows, Linux)**: [`dist/MuetSans-Regular.ttf`](dist/MuetSans-Regular.ttf) (188 KB)
- **Web**: [`dist/MuetSans-Regular.woff2`](dist/MuetSans-Regular.woff2) (70.9 KB)

### Using on the Web

```css
@font-face {
  font-family: "Muet Sans";
  src: url("/fonts/MuetSans-Regular.woff2") format("woff2"),
       url("/fonts/MuetSans-Regular.ttf") format("truetype");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

/* Built-in palettes: normal (universal neutral grey), light, dark */
.french {
  font-family: "Muet Sans", system-ui, sans-serif;
  font-palette: light; /* or dark */
}

/* Optional: custom silent-letter color and smooth fade toggle */
@font-palette-values --custom-fade {
  font-family: "Muet Sans";
  base-palette: 0;
  override-colors: 0 #11182740;
}
```

Disable fading cleanly on non-French text or when toggling comparison views with `font-feature-settings: "calt" 0, "rclt" 0;` (or an opaque `@font-palette-values` override).

---

## How It Works

All silent-letter detection and fading happen strictly inside the OpenType binary tables:

1. **6-stage `GSUB` shaping engine** (`calt` & `rclt`, compiled before `liga` so `fi`/`fl` ligatures never mask contexts):
   - **Stage 0 (`mark_ident_unsafe`)**: Marks adjacent letters `UNSAFE_TO_BREAK` so Chrome/Safari live `<textarea>` editing reshapes whole words keystroke-by-keystroke.
   - **Stage 1 (`protect_exceptions`)**: Protects digraphs (`ch`, `ph`, `sh` excluding `désh*`/`transh*`), monosyllables (`je`, `me`, `te`, `se`, `le`, `de`, `ne`, `ce`, `que`, `les`, `des`, `mes`, ...), contextual compass `l'est`/`nord-est`/`sud-est`, hyphenated `vingt-`, inverted `-t-`, and 380+ pronounced-final exceptions & suffixes (`-ex`, `-ox`, `-ax`, `-yx`, `-ynx`, `-ing`).
   - **Stage 2 (`force_silent`)**: Fades verified internal silent letters (`sept`, `compter`, `baptême`, `sculpteur`, `automne`, `condamner`, `doigt`, `vingtaine`, `fils`, `outil`, `clef`, `œufs`, `monsieur`, `oignon`, `août`) and verified 3rd-person plural `-ent` verbs (including contextual `ils`/`elles` homograph disambiguation like `ils président` vs `le président`).
   - **Stage 3 (`general_silent`)**: Applies productive French phonological rules for silent `h`, silent final consonants (`s`, `t`, `d`, `x`, `z`, `p`, `g`), pre-`s` clusters, `-er` / `-ers`, `-nc`, and final silent `e` / `-es` using word-boundary `ignore sub` lookahead.
   - **Stage 4 (`liaison_unfade`)**: Restores normally silent word-final consonants before vowels and `h muet` (`Les hommes`, `aux amis`, `est un`, `dit-elle`, `peut-être`), while blocking liaisons before `h aspiré` (`les héros`, `des hiboux`), before/after `et`, and handling contextual `six`/`dix` (`six chats` vs `six amis` vs `J'en ai six.`).
   - **Stage 5 (`normalize_transient`)**: Restores transient `.keep` and `.noliaison` glyphs so output is strictly 1-to-1 base + `.silent` glyphs.
2. **Universal Color Rendering (`COLR` v0 + `CPAL` v1)**:
   - Maps all 88 French `.silent` glyphs (lowercase, uppercase, accented `àâäæçéèêëîïôöœùûüÿ`) to their base outlines via `COLR` v0 with `CPAL` v1 alpha palettes (`normal`, `light`, `dark`).
   - Uses TrueType **composite glyphs** in `glyf` as monochrome fallback on renderers that ignore `COLR`, and adds `U+202F` (Narrow No-Break Space) for French punctuation spacing.
3. **Zero Layout Shift (`GPOS`)**:
   - Extends every `PairPos` Format 1/2 and `MarkBasePos` table so `.silent` glyphs inherit the exact kerning of their base glyphs (**0 units drift** vs Geist Regular).

---

## Measured Accuracy & Verification

Every metric below is measured automatically by [`tests/test_font.py`](tests/test_font.py) and [`scripts/evaluate_lexique.py`](scripts/evaluate_lexique.py) (v0.3.0):

| Benchmark | Exact Match | Precision | Recall | F1 | FPR |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Curated French Gold Suite** (231 words + 67 sentences, 19 categories) | **298 / 298 (100.00%)** | **100.00%** | **100.00%** | **100.00%** | **0.000%** |
| **Independent Lexique383 Top 10,000** (unweighted, held-out) | **9,989 / 10,000 (99.89%)** | **99.99%** | **99.89%** | **99.94%** | **0.002%** |
| **Independent Lexique383 Top 10,000** (frequency-weighted, held-out) | **99.42%** | **100.00%** | **99.04%** | **99.52%** | **0.000%** |
| **Ambiguous Homographs** (Lexique383, >10% split) | Conservative non-fading on **35 / 39 (89.74%)** variable chars | — | — | — | — |

### Binary, Performance & Compatibility Checks

- **Sizes**: `MuetSans-Regular.ttf` = **188 KB**; `MuetSans-Regular.woff2` = **70.9 KB** (165 `GSUB` lookups, 1,569 subtables, 7,743 bytes below the 16-bit `LookupList` ceiling).
- **Kerning drift**: **0 units** X-advance and per-glyph positioning difference vs `Geist-Regular.ttf`.
- **Shaping speed**: **~0.27 s** for 1,000 French sentences via HarfBuzz (`~0.27 ms` per sentence).
- **Cross-shaper parity**: **298 / 298 (100%)** identical glyph and advance output between HarfBuzz (`ot`) and Apple CoreText (`coretext`) on macOS.
- **Browser verification**: Tested in Chromium (`site/` showcase) covering Light/Dark `@font-palette-values`, zero-shift split comparison (`492px × 117px` exact match), live keystroke-by-keystroke `<textarea>` reshaping, curated examples, and `375px` mobile layout with zero horizontal overflow.

### Honest Limitations (OpenType Boundaries)

Because OpenType shaping runs statically per line without a syntactic parser:
- **Syntax-dependent homographs**: Non-pronoun subjects before `-ent` homographs (e.g., *les ministres président* vs *le président*) stay conservatively unfaded on `en` (only `t` fades), while `ils`/`elles` subjects are disambiguated contextually.
- **Ambiguous high-frequency words**: Words whose final consonant varies by syntax or region (`plus`, `tous`, `os`, `exact`) are deliberately kept unfaded to avoid misleading learners.
- **Optional internal schwas**: Spoken drops like *samedi* (`/samdi/`) or *petit* (`/pti/`) are intentionally kept unfaded; only standard silent letters are faded.
- **Cross-line liaisons & rare proper nouns**: OpenType shapes one visual line at a time, so liaisons cannot span line wraps, and uncommon foreign/proper nouns may occasionally follow French default rules.

---

## Reproducible Build Pipeline

Requires Python 3.10+ (`fonttools`, `brotli`) and HarfBuzz CLI (`hb-shape`) for tests.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Fetch upstream base font (Geist Regular OFL 1.1) and dictionaries
python scripts/fetch_assets.py

# 2. Extract curated French rules from MIT/Apache-2.0 datasets (never touches Lexique383)
python scripts/process_french_data.py

# 3. Compile dist/MuetSans-Regular.ttf and dist/MuetSans-Regular.woff2 (and sync site/fonts/)
python scripts/build_font.py

# 4. Run full automated test suite
python -m unittest discover -s tests -v

# 5. Run independent held-out Lexique383 benchmark
python scripts/evaluate_lexique.py --ttf dist/MuetSans-Regular.ttf --top-n 10000
```

### Run the Interactive Showcase Locally

```bash
python3 -m http.server 8000 --directory site
```

---

## Demo Video

[`demo/`](demo/) contains a deterministic 16.0-second Parisian bistro kinetic typography showcase driven by the compiled `MuetSans-Regular.woff2` font (single unbroken text nodes, zero JS fading spans) and [`scripts/record_demo.py`](scripts/record_demo.py) captures it frame-by-frame on a virtual clock into 60 fps H.264 MP4s.

### Preview in a Browser

Serve the repository root so `demo/index.html` can load `../dist/MuetSans-Regular.woff2`:

```bash
python3 -m http.server 8000
# Open http://localhost:8000/demo/index.html (use Space to pause/resume or toggle 16:9 / 9:16)
```

### Render 60 fps MP4 Deliverables

Requires `ffmpeg` on `PATH` and optional Python dependencies in [`requirements-demo.txt`](requirements-demo.txt):

```bash
pip install -r requirements-demo.txt

# Fast 15 fps draft + beat contact sheets
python scripts/record_demo.py --aspect both --draft --contact-sheet

# Final 60 fps 1080p (16:9) and vertical (9:16) MP4 masters + contact sheets
python scripts/record_demo.py --aspect both --fps 60 --contact-sheet
```

Rendered videos (`demo/out/muet-sans-demo-1080p.mp4`, `demo/out/muet-sans-demo-vertical.mp4`) and contact sheets (`demo/out/contact-sheet-16x9.png`, `demo/out/contact-sheet-9x16.png`) are written to `demo/out/` (gitignored).

---

## Project Documentation

- [`docs/RESEARCH.md`](docs/RESEARCH.md) — Prior art, OpenType `COLR`/`CPAL`/`GSUB` analysis, dataset & license audit.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Linguistic specification and 6-stage OpenType binary architecture.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) & [`docs/TASKS.md`](docs/TASKS.md) — Milestones and task tracking.
- [`docs/PROGRESS.md`](docs/PROGRESS.md) & [`docs/HANDOFF.md`](docs/HANDOFF.md) — Implementation log and session handoff.

---

## Licenses & Attribution

- **Font files (`dist/MuetSans-Regular.*`, `site/fonts/*`)**: Licensed under the **SIL Open Font License, Version 1.1** ([`OFL.txt`](OFL.txt)), derived from **Geist** (Copyright 2026 The Geist Project Authors, SIL OFL 1.1).
- **Build scripts, curated rules, tests, and showcase website**: Licensed under the **MIT License** ([`LICENSE`](LICENSE)).
- **Upstream pronunciation data used for rule extraction**:
  - [`open-dict-data/ipa-dict`](https://github.com/open-dict-data/ipa-dict) (`fr_FR.txt`) — MIT License.
  - [`ContentSquare/readapt`](https://github.com/ContentSquare/readapt) (`fr.json`, liaison reference) — Apache License 2.0.
- **Independent held-out evaluation only (not bundled or embedded)**:
  - [`Lexique383`](http://www.lexique.org/) — CC BY-SA 4.0.
