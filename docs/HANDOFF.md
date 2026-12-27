# Muet Sans — Session Handoff

## Current State
- Phase 1 (Research & Architecture) is complete and committed.
- Python 3.12 virtualenv with `fontTools 4.69.1` and `brotli` is available at `~/.cache/muet-sans-venv/bin/python` (kept on local SSD for speed since workspace is on SMB).
- HarfBuzz CLI (`hb-shape`, `hb-view`) is installed at `/opt/homebrew/bin/`.

## Next Task
- **T2 & T3**:
  1. Write `scripts/fetch_assets.py` to download/extract Geist Regular TTF, `ipa-dict` `fr_FR.txt`, `readapt` `fr.json`, and `Lexique383.tsv` into `data/raw/`.
  2. Build the minimal OpenType PoC (`scripts/build_font.py` v0.1) proving composite `glyf` + `COLR` v0 + `CPAL` v1 (3 palettes) + `uni202F` + `GPOS` kerning inheritance + `mark_ident_unsafe` + basic 6-stage `GSUB` (`calt`/`rclt`) on French sentences including liaisons and `h aspiré`.
  3. Verify with `hb-shape`, `hb-view`, and `fontTools` binary validation.

## Key Constraints
- Never embed CC BY-SA data (`Lexique383`) into the font; use only MIT/Apache-2.0 data + original rules for font generation, and reserve `Lexique383` for independent accuracy benchmarking.
- Keep `GPOS` kerning identical between base and `.silent` glyphs (0 px width drift).
- Keep `calt`/`rclt` before `liga` so `fi`/`fl` ligatures never break contextual matching.
