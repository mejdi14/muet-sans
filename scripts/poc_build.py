"""Minimal OpenType proof-of-concept builder and verifier for Muet Sans.

Compiles ``build/tmp/MuetSans-PoC.ttf`` and ``build/tmp/MuetSans-PoC.woff2``
demonstrating:
  - 88 French letters with composite ``.silent`` and empty ``.keep`` glyphs
  - ``uni202F`` (Narrow No-Break Space, 0.55x space width)
  - ``COLR`` v0 + ``CPAL`` v1 (3 palettes)
  - ``GPOS`` PairPos (fmt 1 & 2) + MarkBasePos inheritance
  - 6-stage ``GSUB`` pipeline bound to ``calt`` & ``rclt`` before ``liga``
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.font_ops import (  # noqa: E402
    DEFAULT_BASE_FONT,
    DEFAULT_PALETTES,
    FRENCH_LETTERS,
    add_narrow_nbsp,
    add_silent_and_keep_glyphs,
    build_colr_cpal,
    compile_gsub_before_liga,
    extend_gpos_for_silent,
    get_french_glyph_map,
    save_and_verify_fonts,
    update_name_table,
)

FALLBACK_BASE_FONT = Path(
    "/Users/mejdihafiene/.gemini/antigravity/brain/"
    "6919525e-2995-4b9c-8f26-f91ebaaeb123/scratch/geist-font/Geist/ttf/Geist-Regular.ttf"
)
DEFAULT_TTF_OUT = REPO_ROOT / "build" / "tmp" / "MuetSans-PoC.ttf"
DEFAULT_WOFF2_OUT = REPO_ROOT / "build" / "tmp" / "MuetSans-PoC.woff2"
HB_SHAPE = "/opt/homebrew/bin/hb-shape"


def _cls(name: str, glyphs: list[str]) -> str:
    return f"@{name} = [{' '.join(glyphs)}];"


def build_poc_fea(
    char_to_glyph: dict[str, str],
    base_to_silent: dict[str, str],
    base_to_keep: dict[str, str],
    space_glyphs: list[str],
) -> str:
    """Build the minimal 6-stage OpenType FEA script for PoC verification."""

    def pair(ch: str) -> list[str]:
        g_lo = char_to_glyph[ch.lower()]
        g_hi = char_to_glyph[ch.upper()]
        return [g_lo, g_hi] if g_lo != g_hi else [g_lo]

    def pair_s(ch: str) -> list[str]:
        return [base_to_silent[g] for g in pair(ch)]

    def pair_k(ch: str) -> list[str]:
        return [base_to_keep[g] for g in pair(ch)]

    all_base = list(base_to_silent.keys())
    all_silent = list(base_to_silent.values())
    all_keep = list(base_to_keep.values())
    all_word = all_base + all_silent + all_keep

    vowel_chars = "aeiouyàâäæéèêëîïôöœùûüÿ"
    vowel_glyphs = [g for ch in vowel_chars for g in pair(ch)]

    lines = [
        "languagesystem DFLT dflt;",
        "languagesystem latn dflt;",
        "",
        _cls("LETTER", all_base),
        _cls("SILENT", all_silent),
        _cls("KEEP", all_keep),
        _cls("WORD", all_word),
        _cls("SPACE", space_glyphs),
        _cls("VOWEL", vowel_glyphs),
        "",
        _cls("A", pair("a")),
        _cls("C", pair("c")),
        _cls("D", pair("d")),
        _cls("E", pair("e")),
        _cls("E_ACUTE", pair("é")),
        _cls("F", pair("f")),
        _cls("H", pair("h")),
        _cls("I", pair("i")),
        _cls("L", pair("l")),
        _cls("M", pair("m")),
        _cls("N", pair("n")),
        _cls("O", pair("o")),
        _cls("P", pair("p")),
        _cls("R", pair("r")),
        _cls("S", pair("s")),
        _cls("T", pair("t")),
        _cls("U", pair("u")),
        _cls("V", pair("v")),
        _cls("X", pair("x")),
        "",
        _cls("E_KEEP", pair_k("e")),
        _cls("H_KEEP", pair_k("h")),
        _cls("C_KEEP", pair_k("c")),
        _cls("S_KEEP", pair_k("s")),
        _cls("E_ANY", pair("e") + pair_k("e")),
        "",
        _cls("E_SILENT", pair_s("e")),
        _cls("H_SILENT", pair_s("h")),
        _cls("L_SILENT", pair_s("l")),
        _cls("N_SILENT", pair_s("n")),
        _cls("P_SILENT", pair_s("p")),
        _cls("S_SILENT", pair_s("s")),
        _cls("T_SILENT", pair_s("t")),
        _cls("X_SILENT", pair_s("x")),
        "",
        # Stage 0: incremental shaping safety (forces UNSAFE_TO_BREAK inside words)
        "lookup ident_letter {",
        "    sub @LETTER by @LETTER;",
        "} ident_letter;",
        "",
        "lookup mark_ident_unsafe {",
        "    sub @LETTER' lookup ident_letter @LETTER;",
        "} mark_ident_unsafe;",
        "",
        # Stage 1: protect exceptions -> .keep
        "lookup to_keep {",
    ]
    for base, keep in base_to_keep.items():
        lines.append(f"    sub {base} by {keep};")
    lines += [
        "} to_keep;",
        "",
        "lookup to_silent {",
    ]
    for base, silent in base_to_silent.items():
        lines.append(f"    sub {base} by {silent};")
    lines += [
        "} to_silent;",
        "",
        "lookup to_base_from_silent {",
    ]
    for base, silent in base_to_silent.items():
        lines.append(f"    sub {silent} by {base};")
    lines += [
        "} to_base_from_silent;",
        "",
        "lookup protect_exceptions {",
        "    # Digraphs ch / ph / sh: keep h",
        "    sub [@C @P @S] @H' lookup to_keep;",
        "    # fils: keep final s (Stage 2 fades l)",
        "    ignore sub @WORD @F @I @L @S';",
        "    ignore sub @F @I @L @S' @WORD;",
        "    sub @F @I @L @S' lookup to_keep;",
        "    # avec: keep final c",
        "    ignore sub @WORD @A @V @E @C';",
        "    ignore sub @A @V @E @C' @WORD;",
        "    sub @A @V @E @C' lookup to_keep;",
        "    # les / des / mes: keep e so only final s fades in Stage 3",
        "    ignore sub @WORD [@L @D @M] @E' @S;",
        "    ignore sub [@L @D @M] @E' @S @WORD;",
        "    sub [@L @D @M] @E' lookup to_keep @S;",
        "} protect_exceptions;",
        "",
        # Stage 2: specific silent-letter overrides -> .silent
        "lookup force_silent {",
        "    # fils: silent l",
        "    ignore sub @WORD @F @I @L' @S_KEEP;",
        "    ignore sub @F @I @L' @S_KEEP @WORD;",
        "    sub @F @I @L' lookup to_silent @S_KEEP;",
        "    # parlent: silent -ent (3pl verb)",
        "    ignore sub @WORD @P @A @R @L @E' @N' @T';",
        "    ignore sub @P @A @R @L @E' @N' @T' @WORD;",
        "    sub @P @A @R @L @E' lookup to_silent @N' lookup to_silent @T' lookup to_silent;",
        "} force_silent;",
        "",
        # Stage 3: general silent letters (h, final s/t/p/x, then final e before end or s.silent)
        "lookup general_silent_h_and_finals {",
        "    # Silent h (ch/ph/sh already protected as h.keep)",
        "    sub @H' lookup to_silent;",
        "    # Word-final silent s / t / p / x",
        "    ignore sub [@S @T @P @X]' @WORD;",
        "    sub [@S @T @P @X]' lookup to_silent;",
        "} general_silent_h_and_finals;",
        "",
        "lookup general_silent_e {",
        "    # Word-final silent e",
        "    ignore sub @E' @WORD;",
        "    sub @E' lookup to_silent;",
        "} general_silent_e;",
        "",
        "lookup general_silent_es {",
        "    # Word-final silent -es (where s is already s.silent; les/des/mes are e.keep)",
        "    ignore sub @E' @S_SILENT @WORD;",
        "    sub @E' lookup to_silent @S_SILENT;",
        "} general_silent_es;",
        "",
        # Stage 4: contextual French liaisons (les/mes/aux before vowels & h muet, excluding héros)
        "lookup liaison_unfade {",
        "    # Exclude h aspiré héros",
        "    ignore sub [@L @M] @E_ANY @S_SILENT' @SPACE @H_SILENT @E_ACUTE @R @O;",
        "    ignore sub @A @U @X_SILENT' @SPACE @H_SILENT @E_ACUTE @R @O;",
        "    # les / mes before vowel or h muet",
        "    ignore sub @WORD [@L @M] @E_ANY @S_SILENT';",
        "    sub [@L @M] @E_ANY @S_SILENT' lookup to_base_from_silent @SPACE [@VOWEL @H_SILENT];",
        "    # aux before vowel or h muet",
        "    ignore sub @WORD @A @U @X_SILENT';",
        "    sub @A @U @X_SILENT' lookup to_base_from_silent @SPACE [@VOWEL @H_SILENT];",
        "} liaison_unfade;",
        "",
        # Stage 5: cleanup normalization (must be defined AFTER Stage 4 so it runs last)
        "lookup normalize_keep {",
    ]
    for base, keep in base_to_keep.items():
        lines.append(f"    sub {keep} by {base};")
    lines += [
        "} normalize_keep;",
        "",
        # Attach all 6 stages to calt and rclt (executed in lookup order before liga)
        "feature calt {",
        "    lookup mark_ident_unsafe;",
        "    lookup protect_exceptions;",
        "    lookup force_silent;",
        "    lookup general_silent_h_and_finals;",
        "    lookup general_silent_e;",
        "    lookup general_silent_es;",
        "    lookup liaison_unfade;",
        "    lookup normalize_keep;",
        "} calt;",
        "",
        "feature rclt {",
        "    lookup mark_ident_unsafe;",
        "    lookup protect_exceptions;",
        "    lookup force_silent;",
        "    lookup general_silent_h_and_finals;",
        "    lookup general_silent_e;",
        "    lookup general_silent_es;",
        "    lookup liaison_unfade;",
        "    lookup normalize_keep;",
        "} rclt;",
    ]
    return "\n".join(lines) + "\n"


def run_hb_shape(
    font_path: Path, text: str, *, extra_args: list[str] | None = None
) -> tuple[str, list[dict]]:
    cmd = [HB_SHAPE, str(font_path), "--output-format=json"]
    if extra_args:
        cmd.extend(extra_args)
    cmd.append(text)
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    data = json.loads(proc.stdout)

    cmd_txt = [HB_SHAPE, str(font_path)]
    if extra_args:
        cmd_txt.extend(extra_args)
    cmd_txt.append(text)
    txt = subprocess.run(cmd_txt, check=True, capture_output=True, text=True).stdout.strip()
    return txt, data


def inspect_cpal_bytes(ttf_path: Path) -> list[dict]:
    font = TTFont(ttf_path)
    cpal = font["CPAL"]
    name_table = font["name"]
    out = []
    for idx, (palette, ptype) in enumerate(zip(cpal.palettes, cpal.paletteTypes)):
        c = palette[0]
        label_id = cpal.paletteLabels[idx] if cpal.paletteLabels else 0xFFFF
        label = (
            name_table.getDebugName(label_id)
            if label_id != 0xFFFF
            else None
        )
        out.append(
            {
                "palette": idx,
                "version": cpal.version,
                "flag": hex(ptype),
                "label": label,
                "bgra_hex": f"B={c.blue:02X} G={c.green:02X} R={c.red:02X} A={c.alpha:02X}",
                "rgba_hex": f"#{c.red:02X}{c.green:02X}{c.blue:02X}{c.alpha:02X}",
            }
        )
    font.close()
    return out


def resolve_base_font(cli_path: str | None) -> Path:
    if cli_path:
        return Path(cli_path)
    repo_default = REPO_ROOT / DEFAULT_BASE_FONT
    if repo_default.exists():
        return repo_default
    return FALLBACK_BASE_FONT


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Muet Sans OpenType PoC font.")
    parser.add_argument("--base-font", help="Path to base Geist-Regular.ttf")
    parser.add_argument("--ttf-out", default=str(DEFAULT_TTF_OUT))
    parser.add_argument("--woff2-out", default=str(DEFAULT_WOFF2_OUT))
    args = parser.parse_args()

    base_font_path = resolve_base_font(args.base_font)
    ttf_out = Path(args.ttf_out)
    woff2_out = Path(args.woff2_out)
    if not base_font_path.exists():
        raise FileNotFoundError(f"Base font not found: {base_font_path}")

    font = TTFont(base_font_path)
    char_to_glyph = get_french_glyph_map(font, FRENCH_LETTERS)
    unique_base_glyphs = list(dict.fromkeys(char_to_glyph.values()))

    nbsp_narrow = add_narrow_nbsp(font, width_ratio=0.55)
    base_to_silent, base_to_keep = add_silent_and_keep_glyphs(font, unique_base_glyphs)
    build_colr_cpal(font, base_to_silent, DEFAULT_PALETTES)
    gpos_stats = extend_gpos_for_silent(font, base_to_silent)

    cmap = font.getBestCmap()
    space_glyphs = [cmap[0x0020]]
    for cp in (0x00A0, 0x202F):
        if cp in cmap and cmap[cp] not in space_glyphs:
            space_glyphs.append(cmap[cp])

    fea_text = build_poc_fea(char_to_glyph, base_to_silent, base_to_keep, space_glyphs)
    gsub_stats = compile_gsub_before_liga(font, fea_text)
    update_name_table(font, version="0.1.0")

    ttf_size, woff2_size = save_and_verify_fonts(font, ttf_out, woff2_out)
    font.close()

    print(f"Base font: {base_font_path}")
    print(f"Added glyphs: {len(base_to_silent)} .silent, {len(base_to_keep)} .keep, {nbsp_narrow}")
    print(f"GSUB stats: {gsub_stats}")
    print(f"GPOS stats: {gpos_stats}")
    print(f"CPAL bytes: {inspect_cpal_bytes(ttf_out)}")
    print(f"Output TTF:   {ttf_out} ({ttf_size:,} bytes)")
    print(f"Output WOFF2: {woff2_out} ({woff2_size:,} bytes)")

    test_sentences = [
        "Les hommes et les héros parlent beaucoup avec mes amis et mon fils.",
        "LES HOMMES ET LES HÉROS PARLENT.",
        "fils",
        "chat phare shoote aux amis aux héros",
    ]
    print("\n--- HarfBuzz Shaping (default features) ---")
    for s in test_sentences:
        txt, _ = run_hb_shape(ttf_out, s)
        print(f"IN : {s}\nOUT: {txt}")

    print("\n--- HarfBuzz Shaping (--features=-calt,-rclt) ---")
    off_txt, _ = run_hb_shape(ttf_out, test_sentences[0], extra_args=["--features=-calt,-rclt"])
    print(f"OFF: {off_txt}")

    print("\n--- HarfBuzz unsafe_to_break flags check on 'parlent' ---")
    _, flag_data = run_hb_shape(ttf_out, "parlent", extra_args=["--show-flags"])
    print(flag_data)

    kern_text = "Les hommes parlent. AVATAR To Va."
    _, base_data = run_hb_shape(base_font_path, kern_text)
    _, poc_data = run_hb_shape(ttf_out, kern_text)
    base_adv = sum(g["ax"] for g in base_data)
    poc_adv = sum(g["ax"] for g in poc_data)
    diff = poc_adv - base_adv
    print("\n--- Kerning / Advance Verification ---")
    print(f"Text: {kern_text!r}")
    print(f"Base Geist total X advance: {base_adv}")
    print(f"MuetSans PoC total X advance: {poc_adv}")
    print(f"Diff: {diff} units")
    if len(base_data) == len(poc_data):
        per_glyph_diffs = [
            (b["g"], p["g"], b["ax"], p["ax"])
            for b, p in zip(base_data, poc_data)
            if b["ax"] != p["ax"] or b["dx"] != p["dx"] or b["dy"] != p["dy"]
        ]
        print(f"Per-glyph diffs: {per_glyph_diffs}")

    return 0 if diff == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
