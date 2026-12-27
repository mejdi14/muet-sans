# Muet Sans — Progress Log

## 2026-12-27 — Phase 1 Complete (Research & Architecture)
- Inspected Jiiwon Lee's `SilentLetters-Regular.ttf` (171 KB): confirmed composite `glyf` + `COLR` v0 + `CPAL` + `GSUB` `calt`/`rclt` + `GPOS` kerning inheritance.
- Studied `paulirish/chromatype` (`docs/how-it-works.md`): adopted `COLR` v0 + `CPAL` v1 (universal Chrome/Firefox/Safari support, unlike `COLR` v1), `mark_ident_unsafe` fix for Chrome live `<textarea>` editing, case-insensitive 2-glyph classes, and 16-bit `LookupList` headroom tracking.
- Audited `ContentSquare/readapt` (Apache 2.0) and `open-dict-data/ipa-dict` (MIT, 245,972 entries) for French pronunciation data and `h aspiré` / liaison lists; reserved `Lexique383` (CC BY-SA 4.0) strictly as an independent offline validation dataset.
- Selected **Geist Regular TTF** (v1.10.0, 126 KB, SIL OFL 1.1) as base font after verifying French glyph coverage and `GPOS` tables (adding `\u202F` narrow no-break space in build).
- Established repository governance (`AGENTS.md`, `docs/RESEARCH.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/TASKS.md`, `docs/HANDOFF.md`, `.gitignore`, licenses).
