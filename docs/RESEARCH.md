# Muet Sans — Technical & Linguistic Research

## 1. Prior Art & OpenType Inspiration

### 1.1 Silent Letters (Jiiwon Lee)
- **URL**: `https://studio.jiiwon.com/silent-letters/` (referenced from `@jiiwonlee` on X).
- **License**: SIL OFL 1.1 (based on Geist Regular).
- **Verified OpenType internals** (inspected `SilentLetters-Regular.ttf`, 171 KB):
  - **Glyph strategy**: Adds 52 `.dim` glyphs (`a.dim`–`z.dim`, `A.dim`–`Z.dim`) as **TrueType composite glyphs** (`numberOfContours = -1`) referencing the base outline. Zero contour duplication and graceful monochrome fallback on renderers that ignore `COLR`.
  - **Color strategy**: `COLR` v0 (52 entries, each pointing `x.dim` -> `x` with palette slot `0`) + `CPAL` v0 (`[#80808073]`, mid-grey at ~45% alpha). Websites override slot `0` via CSS `@font-palette-values` and even animate toggling via `transition: font-palette`.
  - **Shaping strategy**: `GSUB` `calt` + `rclt` (4 lookups, ~1,078 Type 6 Format 3 chaining contextual subtables + Type 1 normalization). Runs before `liga` (lookup 41).
  - **Kerning**: Extends `GPOS` so `.dim` glyphs inherit base kerning pairs.

### 1.2 Geist Mono Highlight & ChromaType (Paul Irish)
- **URLs**: `https://geist-mono-highlight.vercel.app/`, `https://github.com/paulirish/chromatype` (`docs/how-it-works.md`).
- **Key verified engineering findings**:
  1. **COLRv0 + CPAL v1 vs COLRv1**:
     - `COLR` v0 + `CPAL` v1 works across **Chrome, Firefox, Safari (macOS CoreText & iOS WebKit), Windows DirectWrite, and Linux HarfBuzz/FreeType**.
     - `COLR` v1 is **still unsupported in Safari/WebKit** as of 2026; therefore `COLR` v0 + `CPAL` v1 is strictly superior for universal compatibility.
     - `CPAL` color records are 4-byte `BGRA` with native alpha channel support in `COLR` v0.
  2. **Live `<textarea>` incremental shaping bug in Chrome/Blink**:
     - Blink caches `ShapeResult` runs at safe-to-break boundaries. Typing a new character at the end of a previously plain word will not reshape the earlier letters unless HarfBuzz marks them `HB_GLYPH_FLAG_UNSAFE_TO_BREAK`.
     - **Fix**: A tiny ~30-byte identity contextual lookup (`mark_ident_unsafe`) matching any two adjacent word glyphs with a `delta=0` substitution forces `UNSAFE_TO_BREAK` across the whole word, giving instant keystroke-by-keystroke updates with `0.000 px` width drift.
  3. **16-bit OpenType `LookupList` ceiling**:
     - `GSUB` `LookupList` offsets are `uint16` (`<= 65,535` bytes). Even with 32-bit `Type 7` Extension subtables, lookup headers and 8-byte extension wrappers must stay well inside 65 KB.
  4. **Case-insensitive matching without combinatorial explosion**:
     - Representing each letter position as a 2-glyph class `[lower, upper]` handles lowercase, Title Case, and ALL CAPS with constant rule count.
  5. **1-to-1 glyph preservation**:
     - Never use multi-character ligatures to encode silent letters — strict 1-to-1 substitution preserves caret movement, selection, search (`Ctrl+F`), screen readers, and copy-paste.

### 1.3 Readapt (Contentsquare Foundation)
- **URL**: `https://github.com/ContentSquare/readapt`
- **License**: Apache License 2.0.
- **How it works**: Software/DOM-level adaptation (Chrome extension & MS Word add-in), NOT an OpenType font.
- **Valuable French linguistic resources inside Readapt**:
  - `packages/dictionaries/src/fr/fr.json`: 121,145 French words with grapheme-to-phoneme alignment, silent-letter indices (`phoneme == 0`), and explicit **`h aspiré` tagging (`phoneme == -1`)** vs `h muet` (`phoneme == 0`).
  - `packages/text-engine/src/text-engine/fr/fr.constants.ts`: Curated French liaison trigger words (`les`, `des`, `dans`, `très`, `petit`, `grand`, `chez`, etc.) and liaison exclusions (`onze`, `et`, `oui`, `ouistiti`, etc.).
  - **Observed limitations of Readapt's dictionary**:
    - Omits `œ` ligature words (`œuf`, `œufs`, `bœuf`, `bœufs`).
    - Groups `-er`, `-ez`, `et`, `-aient`, `-ant`, `-ons` into vowel digraphs (so `enfant` has no silent `t`, while `enfants` marks both `t` and `s` silent; `parlaient` marks nothing silent while `parlent` marks `ent` silent).
    - Keeps `qu`/`gu`/`ge`, double consonants, optional internal schwas, and ambiguous words (`plus`, `tous`, `six`, `dix`, `exact`) conservatively unfaded — good pedagogical discipline we adopt.

## 2. French Pronunciation Datasets & Licensing Audit

| Resource | Entries | License | Compatibility | Role in Muet Sans |
| --- | ---: | --- | --- | --- |
| `open-dict-data/ipa-dict` (`fr_FR.txt`) | 245,972 | MIT | Compatible with SIL OFL 1.1 & MIT | Primary IPA pronunciation oracle for rule mining & exception extraction |
| `ContentSquare/readapt` (`fr.json`, `fr.constants.ts`) | 121,145 | Apache 2.0 | Compatible with SIL OFL 1.1 & MIT | Secondary alignment oracle, `h aspiré` word list, liaison trigger reference |
| `Lexique383` (`OpenLexicon`) | ~142,000 | CC BY-SA 4.0 | ShareAlike on derivative data | **Independent offline evaluation benchmark only** (NOT embedded in font or distributed) for frequency-weighted accuracy reporting |

## 3. Base Font Selection & Licensing Audit

| Candidate | Base Regular TTF Size | License | French Glyph Coverage | Decision |
| --- | ---: | --- | --- | --- |
| **Geist Regular** (`vercel/geist-font` v1.10.0) | **126 KB** | SIL OFL 1.1 | Complete French Latin + `œ/Œ/æ/Æ/«/»/’/…/–/—/€/\u00A0` (only missing `\u202F`, easily added) | **Selected** — compact, sharp editorial sans-serif, clean `glyf` + `GPOS` |
| Inter Regular (`rsms/inter` v4.1) | 412 KB | SIL OFL 1.1 | Complete + Cyrillic/Greek/Vietnamese | Rejected as primary due to 3.3× larger base footprint |

Under SIL OFL 1.1, modifying Geist Regular into **Muet Sans** is permitted provided:
1. The derivative does not use the Reserved Font Name ("Geist").
2. The derivative is distributed under SIL OFL 1.1 (`OFL.txt`) with upstream copyright notice preserved.

## 4. OpenType Technique Selection: Evidence-Based Verdict

- **Chosen**: `GSUB` (`Type 1` + `Type 6 Format 3`, wrapped in `Type 7` Extensions as needed) + `COLR` v0 + `CPAL` v1 (3 palettes) + TrueType composite `glyf` fallback + extended `GPOS` kerning + `mark_ident_unsafe` incremental-shaping fix.
- **Rejected alternatives**:
  - *COLRv1 with `0xFFFF` foreground alpha*: Breaks completely in Safari/WebKit (renders monochrome/solid).
  - *Separate thin/dotted outlines instead of COLR*: Hurts legibility and bloats `glyf` size, while failing to offer smooth opacity fading or theme adaptation.
  - *Pure dictionary enumeration in GSUB*: French has >140k inflected forms; enumerating words overflows OpenType's 16-bit `LookupList` ceiling and bloats WOFF2. A rule-first + compact exception + contextual liaison architecture achieves >95% coverage in a fraction of the lookup budget.
