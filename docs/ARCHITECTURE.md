# Muet Sans — Architecture & Linguistic Specification

## 1. Linguistic Specification: What Counts as a Silent Letter?

Muet Sans follows a **precision-first French phonetic standard** (Standard Metropolitan French). When pronunciation is ambiguous or regional, we avoid fading.

### 1.1 Letters We Fade (Genuinely Silent)
1. **Silent `h`**: Word-initial (`homme`, `heure`, `hôtel`, `hiver`, `haricot`), intervocalic (`cahier`, `trahir`, `dehors`, `bonheur`), post-consonantal (`thé`, `théâtre`, `rhume`, `rythme`), and word-final (`ah`, `oh`, `eh`), **except** in consonant digraphs `ch`, `ph`, `sh`.
2. **Silent final consonants** (`s`, `t`, `d`, `x`, `z`, `p`, `g`) and final silent consonant clusters (`-ts`, `-ds`, `-ps`, `-gs`, `-cts`, `-rts`, `-rds`, `-nts`, `-nds`, `-mps`, `-rps`, `-ngs`), excluding dictionary-verified pronounced exceptions (`fils`, `ours`, `bus`, `virus`, `sept`, `huit`, `but`, `net`, `sud`, `avec`, `index`, `gaz`, `cap`, `stop`, `-ing`, etc.).
3. **Silent final `r` in `-er` / `-ers`**: Infinitives and `-er`/`-ier` nouns/adjectives (`parler`, `manger`, `aller`, `premier`, `boulanger`, `papier`, `cahier`) plus `monsieur`/`messieurs`/`gars`, excluding pronounced `-er` words (`mer`, `fer`, `ver`, `cher`, `hier`, `fier`, `amer`, `hiver`, `enfer`, `cancer`, `super`, `laser`, `leader`, etc.).
4. **Silent final `c`, `f`, `l`, `b` (lexical & nasal-coda rules)**:
   - `-nc` / `-ncs` (`blanc`, `franc`, `banc`, `tronc`, `jonc`, `flanc`, excluding `donc`, `zinc`).
   - Verified silent finals: `tabac`, `estomac`, `croc`, `accroc`, `escroc`, `porc`, `clerc`, `caoutchouc`, `respect`, `aspect`, `instinct`, `distinct`, `succinct`, `échecs`; `clef`/`clefs`, `œufs`, `bœufs`, `nerfs`; `outil`, `fusil`, `gentil`, `persil`, `sourcil`, `nombril`, `baril`, `chenil`, `fournil`, `pouls`, `cul`, `saoul`, `fils` (silent `l`); `plomb`, `aplomb`.
5. **Silent final unaccented `e` (and `-es`)**:
   - Polysyllabic words (`table`, `femme`, `homme`, `grande`, `année`, `vie`, `parle`, `tables`, `grandes`, `années`, `parles`).
   - **Never** monosyllabic schwa words (`je`, `me`, `te`, `se`, `le`, `de`, `ne`, `ce`, `que`) or monosyllabic `/e/` `-es` words (`les`, `des`, `mes`, `tes`, `ses`, `ces`, `es` — where only `s` fades).
6. **Silent 3rd-person plural verb `-ent`**:
   - Unambiguous verb endings: `-aient`, `-èrent`, `-irent`, `-urent`, `-îrent`, `-ûrent`, verified `-ssent` (excluding `ressent`/`pressent`/`consent`), and high-frequency unambiguous verb forms (`parlent`, `mangent`, `aiment`, `viennent`, `prennent`, `disent`, `écrivent`, `pensent`, `savent`, `peuvent`, `veulent`, `doivent`, `voient`, `croient`, `jouent`, `travaillent`, `dorment`, `partent`, `sortent`, `vivent`, `suivent`, `courent`, `ouvrent`, `offrent`, `meurent`, `donnent`, `trouvent`, `regardent`, `écoutent`, `restent`, `passent`, `arrivent`, `entrent`, `montent`, `tombent`, `demandent`, `répondent`, `attendent`, `entendent`, `comprennent`, `apprennent`, `mettent`, `battent`, `lisent`, `finissent`, `choisissent`, `réussissent`, `connaissent`, `paraissent`, `laissent`, `fassent`, `puissent`, `soient`, `aient`, etc.).
   - Contextual homograph disambiguation: `ils`/`elles` + homograph (`président`, `content`, `parent`, `couvent`, `excellent`, `violent`, `résident`, `différent`, `précédent`, `affluent`, `convergent`, `divergent`, `négligent`) fades `ent`; otherwise only `t` fades.
7. **Verified internal silent letters**:
   - `p`: `sept`, `compter`/`compte`/`compt*`, `baptême`/`baptis*`, `sculpt*`, `dompt*`, `exempt*`, `prompt*`, `temps`, `printemps`, `longtemps`, `corps`.
   - `m`: `automne`, `condamn*`, `damn*`.
   - `g`: `doigt*`, `vingt*`.
   - `s`: `est` (verb, except after `l'`/`l’`/`nord-`/`sud-`/`d'`/`d’` where East `/ɛst/` is kept), `lesquels`, `desquels`.
   - Vowels: `o[i]gnon`, `[a]oût`, `p[a]on`, `f[a]on`, `t[a]on`, `pai[e]ment`, `remerci[e]ment`, `dévou[e]ment`, `gai[e]ment`.

### 1.2 Letters We NEVER Fade (Anti-False-Positive Guardrails)
- Multi-letter vowel combinations: `ou`, `au`, `eau`, `ai`, `ei`, `eu`, `œu`, `oi`, `oy`.
- Nasal vowel codas: `an`, `am`, `en`, `em`, `in`, `im`, `yn`, `ym`, `ain`, `aim`, `ein`, `on`, `om`, `un`, `um`, `oin`.
- Consonant digraphs & orthographic soft/hard markers: `ch`, `ph`, `sh`, `gn`, `qu`, `gu` (+ `e/i`), `ge` (+ `a/o`), palatal `il`/`ill`.
- Geminate (double) consonants: `ll`, `mm`, `nn`, `pp`, `tt`, `rr`, `ss`, `cc`, `ff`, `bb`, `dd`, `gg`.
- Optional internal schwas (`petit`, `cheval`, `samedi`, `fenêtre`, `semaine`).
- Genuinely split/ambiguous common words (`plus`, `tous`, `os`, `exact`, `mars` kept pronounced).

### 1.3 Contextual French Liaisons
After silent-letter fading runs, a dedicated liaison pass restores normally silent word-final consonants (`s`, `x`, `z`, `t`, `d`) back to normal (pronounced) when:
1. The word is a verified obligatory/common liaison trigger (`les`, `des`, `ces`, `mes`, `tes`, `ses`, `nos`, `vos`, `leurs`, `aux`, `deux`, `trois`, `six`, `dix`, `quelques`, `quels`, `quelles`, `plusieurs`, `certains`, `autres`, `nous`, `vous`, `ils`, `elles`, `dans`, `sans`, `sous`, `chez`, `très`, `trop`, `tout`, `petit`, `petits`, `grand`, `grands`, `gros`, `mauvais`, `beaux`, `vieux`, `nouveaux`, `bons`, `longs`, `premiers`, `derniers`, `faux`, `vrais`, `jolis`, `est`, `sont`, `ont`, `avez`, `êtes`, `quand` before `il`/`elle`/`on`).
2. Followed by a space (`space`, `uni00A0`) and a vowel-initial word or `h muet` word (`homme`, `heure`, `hôtel`, `hiver`, `histoire`, `habiter`, etc.).
3. **NOT** followed by an `h aspiré` word (`héros`, `haricot`, `haut`, `hibou`, `hache`, `haine`, `hasard`, `honte`, `hors`, `huit`, `handicap`, `hall`, `hamster`, `hangar`, `harpe`, `hâte`, `hausse`, `hauteur`, `hérisson`, `hêtre`, `heurter`, `hiérarchie`, `homard`, `horde`, `houle`, `housse`, `hublot`, `huée`, `hurler`, `hutte`, etc.) or non-liaison words (`onze`, `onzième`, `oui`, `ouistiti`, `yaourt`, `yacht`, `yoga`).
4. **Forbidden liaison**: `et` is NEVER un-faded before vowels (`et un` keeps `t` faded).
5. Contextual `six`/`dix`: keeps `x` standalone and before vowels (`/sis/`, `/siz/`); fades `x` before consonants (`si[x] chats`, `di[x] livres`).

---

## 2. OpenType Binary Architecture

### 2.1 Glyph Set & Fallback Design
- Base French letter alphabet `@LETTER`: 84 glyphs (`a-z`, `A-Z`, `àâäæçéèêëîïôöœùûüÿ` and uppercase).
- Added typography glyph: `uni202F` (Narrow No-Break Space, width = 50% of `space`) so French punctuation spacing (`«\u202F...\u202F»`, `\u202F?`, `\u202F!`) never triggers OS font fallback.
- For each French letter `g`:
  - `g.silent`: TrueType composite glyph pointing to `g` (identical `advanceWidth` and `lsb`) + `COLR` v0 entry `[(g, 0)]`.
  - `g.keep`: transient empty glyph (identical `advanceWidth`) normalized back to `g` in Stage 5.

### 2.2 Color Tables (`COLR` v0 + `CPAL` v1)
- `COLR` v0 maps every `g.silent` -> `[(g, 0)]`, sorted strictly by `baseGlyphId`.
- `CPAL` v1 defines 3 single-entry palettes:
  - Palette 0 (`flag = 0x0000`, default `normal`): `#7A7A826B` (translucent mid-grey that fades cleanly on both light and dark surfaces even in apps that don't set CSS `font-palette`).
  - Palette 1 (`flag = 0x0001`, `USABLE_WITH_LIGHT_BACKGROUND`): `#14141840` (dark ink at 25% alpha).
  - Palette 2 (`flag = 0x0002`, `USABLE_WITH_DARK_BACKGROUND`): `#F5F5F747` (light ink at 28% alpha).

### 2.3 Six-Stage `GSUB` Pipeline (bound to `calt` & `rclt`, before `liga`)
```text
Input glyphs
  └─> Stage 0: mark_ident_unsafe (Type 6 no-op identity on adjacent letters -> live textarea fix)
  └─> Stage 1: protect_exceptions (Type 6 case-insensitive word/context rules -> .keep)
  └─> Stage 2: force_silent (Type 6 internal/lexical silent letters & 3pl -ent -> .silent)
  └─> Stage 3: general_silent (Type 6 ignore-sub word-boundary rules -> .silent)
  └─> Stage 4: liaison_unfade (Type 6 liaison triggers + space + vowel/h-muet -> restore base)
  └─> Stage 5: normalize_keep (Type 1 single sub: .keep -> base)
Output glyphs (1-to-1 base + .silent)
```

### 2.4 `GPOS` Kerning Preservation
- Every `PairPos` Format 1 (pair list) and Format 2 (`ClassDef1` / `ClassDef2`) subtable in `GPOS` is extended so `g.silent` inherits the exact class and pair adjustments of `g`.
- Result: toggling silent-letter fading on/off produces **0.000 px horizontal layout shift**.

### 2.5 Compilation & Optimization Strategy
- Built reproducibly in Python with `fontTools` (`feaLib` + direct table builders for `glyf`, `hmtx`, `COLR`, `CPAL`, `GPOS`, `name`, `OS/2`, `WOFF2`).
- Uses `Type 7` Extension subtables automatically via `fontTools` when `GSUB` exceeds 16-bit subtable offsets, while monitoring `LookupList` header offset budget (`< 65,535` bytes).
- Target footprint: **< 260 KB TTF**, **< 110 KB WOFF2**.
