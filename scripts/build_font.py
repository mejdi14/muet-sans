"""End-to-end reproducible font builder for Muet Sans.

Compiles ``data/raw/Geist-Regular.ttf`` + ``data/curated/*.json`` into
``dist/MuetSans-Regular.ttf`` and ``dist/MuetSans-Regular.woff2``.
"""

from __future__ import annotations

import argparse
import json
import shutil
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
    add_noliaison_spaces,
    add_silent_and_keep_glyphs,
    build_colr_cpal,
    compile_gsub_before_liga,
    extend_gpos_for_silent,
    get_french_glyph_map,
    measure_gsub_stats,
    save_and_verify_fonts,
    update_name_table,
)
from scripts.generate_fea import DEFAULT_DATA_DIR, generate_fea  # noqa: E402

DEFAULT_TTF_OUT = REPO_ROOT / "dist" / "MuetSans-Regular.ttf"
DEFAULT_WOFF2_OUT = REPO_ROOT / "dist" / "MuetSans-Regular.woff2"
DEFAULT_FEA_DUMP = REPO_ROOT / "build" / "tmp" / "MuetSans.fea"


def build_font(
    *,
    base_font_path: Path,
    data_dir: Path,
    ttf_out: Path,
    woff2_out: Path | None,
    version: str = "0.3.0",
    dump_fea_path: Path | None = None,
) -> dict[str, object]:
    if not base_font_path.exists():
        raise FileNotFoundError(f"Base font not found: {base_font_path}")

    font = TTFont(base_font_path)
    char_to_glyph = get_french_glyph_map(font, FRENCH_LETTERS)
    unique_base_glyphs = list(dict.fromkeys(char_to_glyph.values()))

    nbsp_narrow = add_narrow_nbsp(font, width_ratio=0.55)
    base_to_silent, base_to_keep = add_silent_and_keep_glyphs(font, unique_base_glyphs)

    cmap = font.getBestCmap()
    if cmap is None:
        raise ValueError("Base font missing Unicode cmap")
    space_glyphs: list[str] = []
    for cp in (0x0020, 0x00A0, 0x202F):
        g = cmap.get(cp)
        if g is None:
            raise ValueError(f"Font missing required space glyph U+{cp:04X}")
        if g not in space_glyphs:
            space_glyphs.append(g)

    space_to_noliaison = add_noliaison_spaces(font, space_glyphs)
    build_colr_cpal(font, base_to_silent, DEFAULT_PALETTES)
    gpos_stats = extend_gpos_for_silent(font, base_to_silent)

    fea_text, fea_stats = generate_fea(
        font,
        base_to_silent=base_to_silent,
        base_to_keep=base_to_keep,
        space_to_noliaison=space_to_noliaison,
        char_to_glyph=char_to_glyph,
        data_dir=data_dir,
    )

    if dump_fea_path is not None:
        dump_fea_path.parent.mkdir(parents=True, exist_ok=True)
        dump_fea_path.write_text(fea_text, encoding="utf-8")

    merge_stats = compile_gsub_before_liga(font, fea_text)
    gsub_stats = measure_gsub_stats(font)
    update_name_table(font, version=version)

    ttf_size, woff2_size = save_and_verify_fonts(font, ttf_out, woff2_out)
    font.close()

    site_fonts_dir = REPO_ROOT / "site" / "fonts"
    if site_fonts_dir.is_dir() and ttf_out.resolve() == DEFAULT_TTF_OUT.resolve():
        shutil.copy2(ttf_out, site_fonts_dir / ttf_out.name)
        if woff2_out is not None and woff2_out.exists():
            shutil.copy2(woff2_out, site_fonts_dir / woff2_out.name)

    if gsub_stats["calt_before_liga"] is False or gsub_stats["rclt_before_liga"] is False:
        raise RuntimeError(f"calt/rclt must precede liga in GSUB: {gsub_stats}")
    if gsub_stats["lookup_list_headroom"] < 0:
        raise RuntimeError(f"GSUB LookupList overflowed 16-bit offset: {gsub_stats}")

    return {
        "base_font": str(base_font_path),
        "version": version,
        "added_silent": len(base_to_silent),
        "added_keep": len(base_to_keep),
        "added_noliaison_spaces": list(space_to_noliaison.values()),
        "narrow_nbsp": nbsp_narrow,
        "fea_stats": fea_stats,
        "merge_stats": merge_stats,
        "gsub_stats": gsub_stats,
        "gpos_stats": gpos_stats,
        "ttf_out": str(ttf_out),
        "ttf_size_bytes": ttf_size,
        "woff2_out": str(woff2_out) if woff2_out else None,
        "woff2_size_bytes": woff2_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Muet Sans TTF & WOFF2 fonts.")
    parser.add_argument("--base-font", default=str(REPO_ROOT / DEFAULT_BASE_FONT))
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--ttf-out", default=str(DEFAULT_TTF_OUT))
    parser.add_argument("--woff2-out", default=str(DEFAULT_WOFF2_OUT))
    parser.add_argument("--version", default="0.3.0")
    parser.add_argument("--dump-fea", default=str(DEFAULT_FEA_DUMP))
    args = parser.parse_args()

    dump_fea_path = Path(args.dump_fea) if args.dump_fea else None
    report = build_font(
        base_font_path=Path(args.base_font),
        data_dir=Path(args.data_dir),
        ttf_out=Path(args.ttf_out),
        woff2_out=Path(args.woff2_out) if args.woff2_out else None,
        version=args.version,
        dump_fea_path=dump_fea_path,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
