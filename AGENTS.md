# AGENTS.md — Muet Sans Operating Guide

## Project Overview

**Muet Sans** is an open-source French sans-serif OpenType font that automatically fades silent letters while preserving original spelling, copy-paste, text selection, and offline rendering with zero JavaScript.

## Architecture At A Glance

- **Base Font**: Geist Regular TTF (SIL OFL 1.1) — renamed to *Muet Sans* under OFL 1.1.
- **Visual Fading**: `COLR` v0 + `CPAL` v1 with TrueType composite fallback glyphs in `glyf` (graceful monochrome fallback if a renderer ignores `COLR`).
  - Palette 0 (default `normal`): neutral translucent grey `#7A7A826B` (legible on both light and dark backgrounds without CSS).
  - Palette 1 (`light`, flag `0x0001`): dark ink at ~25% alpha `#14141840`.
  - Palette 2 (`dark`, flag `0x0002`): light ink at ~28% alpha `#F5F5F747`.
  - Custom websites can override slot `0` via `@font-palette-values`.
- **Shaping Engine (`GSUB`)**: 1-to-1 glyph substitution bound to `calt` and `rclt` (runs before `liga` so `fi`/`fl` ligatures do not mask letter contexts):
  0. Incremental shaping safety (`mark_ident_unsafe`, no-op identity on adjacent letters so Chrome/Safari live `<textarea>` editing reshapes full words).
  1. Exception protection (`protect_exceptions` -> `.keep` transient glyphs, case-insensitive).
  2. Specific silent-letter overrides (`force_silent` -> `.silent`, e.g., internal silent `p`/`m`/`g`/`l`/`c` and verified `-ent` 3pl verbs).
  3. Productive French phonological rules (`general_silent` -> `.silent` using `ignore sub` word-boundary lookahead).
  4. Contextual French liaisons (`liaison_unfade` -> restores `.silent` to normal before vowels and `h muet`, respecting `h aspiré` exclusions and forbidden liaisons like `et`).
  5. Cleanup normalization (`.keep` -> normal base glyph).
- **Kerning**: `GPOS` PairPos tables are extended so every `x.silent` inherits the exact kerning class and pairs of `x`.

## Repository Layout

- `docs/` — Research, architecture, roadmap, tasks, progress, and handoff docs.
- `scripts/` — Reproducible Python build, data processing, rule generation, and evaluation pipeline.
- `data/curated/` — Version-controlled curated French exception lists, liaison lists, `h aspiré` list, and gold evaluation suites.
- `data/raw/` — Gitignored upstream downloads (`Geist-Regular.ttf`, `ipa-dict` `fr_FR.txt`, `readapt` `fr.json`, `Lexique383.tsv` for independent validation).
- `tests/` — Automated HarfBuzz linguistic tests, SFNT binary integrity tests, and browser E2E checks.
- `dist/` — Release-ready `MuetSans-Regular.ttf` and `MuetSans-Regular.woff2`.
- `site/` — Minimal, typography-focused interactive showcase website using the real generated font.

## Environment & Commands

> Note: Keep Python virtualenvs on local SSD (e.g., `~/.cache/muet-sans-venv`) when developing on an SMB/network mount.

- Python interpreter: `PYTHON=~/.cache/muet-sans-venv/bin/python`
- Fetch upstream assets: `$PYTHON scripts/fetch_assets.py`
- Build font: `$PYTHON scripts/build_font.py`
- Run tests: `$PYTHON -m unittest discover -s tests`

## Agent Rules

1. Always read `docs/HANDOFF.md` and `docs/TASKS.md` at the start of a task.
2. Never use JavaScript or DOM spans to simulate silent-letter fading — all fading must happen inside the compiled font.
3. Prioritize linguistic precision: avoid fading uncertain or ambiguous letters; never fade nasal vowel codas (`an/en/in/on/un`) or vowel/consonant digraphs (`ou/au/eau/ai/eu/oi/ch/ph/gn/qu/gu/ge`).
4. Verify every change with HarfBuzz (`hb-shape`) and automated tests before committing.
5. Make small, atomic Conventional Commits. Never rewrite history or push externally without explicit user approval.
6. Update `docs/TASKS.md`, `docs/PROGRESS.md`, and `docs/HANDOFF.md` at the end of each task.
