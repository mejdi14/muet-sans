"""Reusable OpenType manipulation helpers for Muet Sans.

Implements composite ``.silent`` glyphs, transient ``.keep`` glyphs,
``COLR`` v0 + ``CPAL`` v1 color tables, Narrow No-Break Space (U+202F),
``GPOS`` kerning & mark-attachment inheritance, ``GSUB`` insertion before
``liga``, ``name`` table branding, and validated TTF/WOFF2 export.
"""

from __future__ import annotations

import copy
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from fontTools.colorLib.builder import ColorPaletteType, buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import (
    ARGS_ARE_XY_VALUES,
    ROUND_XY_TO_GRID,
    USE_MY_METRICS,
    Glyph,
    GlyphComponent,
)

FRENCH_LOWER_ASCII = "abcdefghijklmnopqrstuvwxyz"
FRENCH_UPPER_ASCII = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
FRENCH_LOWER_ACCENTED = "àâäæçéèêëîïôöœùûüÿ"
FRENCH_UPPER_ACCENTED = "ÀÂÄÆÇÉÈÊËÎÏÔÖŒÙÛÜŸ"
FRENCH_LETTERS: tuple[str, ...] = tuple(
    FRENCH_LOWER_ASCII
    + FRENCH_UPPER_ASCII
    + FRENCH_LOWER_ACCENTED
    + FRENCH_UPPER_ACCENTED
)

SILENT_SUFFIX = ".silent"
KEEP_SUFFIX = ".keep"
NOLIAISON_SUFFIX = ".noliaison"
COMPOSITE_FLAGS = ARGS_ARE_XY_VALUES | ROUND_XY_TO_GRID | USE_MY_METRICS  # 0x0206

DEFAULT_BASE_FONT = Path("data/raw/Geist-Regular.ttf")


@dataclass(frozen=True)
class PaletteSpec:
    """Definition for a single-color CPAL v1 palette."""

    hex_rgba: str
    flag: int
    label: str


DEFAULT_PALETTES: tuple[PaletteSpec, ...] = (
    PaletteSpec(hex_rgba="#7A7A826B", flag=0x0000, label="Neutral (default)"),
    PaletteSpec(
        hex_rgba="#14141840",
        flag=int(ColorPaletteType.USABLE_WITH_LIGHT_BACKGROUND),
        label="Light background",
    ),
    PaletteSpec(
        hex_rgba="#F5F5F747",
        flag=int(ColorPaletteType.USABLE_WITH_DARK_BACKGROUND),
        label="Dark background",
    ),
)


def hex_rgba_to_floats(hex_rgba: str) -> tuple[float, float, float, float]:
    """Convert ``#RRGGBBAA`` hex string to RGBA float tuple in ``[0.0, 1.0]``."""
    raw = hex_rgba.lstrip("#")
    if len(raw) != 8:
        raise ValueError(f"Expected 8-digit RGBA hex color, got {hex_rgba!r}")
    r = int(raw[0:2], 16) / 255.0
    g = int(raw[2:4], 16) / 255.0
    b = int(raw[4:6], 16) / 255.0
    a = int(raw[6:8], 16) / 255.0
    return (r, g, b, a)


def get_french_glyph_map(
    font: TTFont, letters: Sequence[str] = FRENCH_LETTERS
) -> dict[str, str]:
    """Map every French letter code point to its glyph name via ``cmap``."""
    cmap = font.getBestCmap()
    if cmap is None:
        raise ValueError("Font has no Unicode cmap subtable")
    mapping: dict[str, str] = {}
    missing: list[str] = []
    for ch in letters:
        glyph_name = cmap.get(ord(ch))
        if glyph_name is None:
            missing.append(f"{ch} (U+{ord(ch):04X})")
        else:
            mapping[ch] = glyph_name
    if missing:
        raise ValueError(f"Base font is missing French glyphs: {', '.join(missing)}")
    return mapping


def _create_empty_glyph() -> Glyph:
    glyph = Glyph()
    glyph.numberOfContours = 0
    return glyph


def _create_composite_glyph(base_glyph_name: str) -> Glyph:
    glyph = Glyph()
    glyph.numberOfContours = -1
    component = GlyphComponent()
    component.glyphName = base_glyph_name
    component.x = 0
    component.y = 0
    component.flags = COMPOSITE_FLAGS
    glyph.components = [component]
    return glyph


def add_narrow_nbsp(
    font: TTFont, width_ratio: float = 0.55, glyph_name: str = "uni202F"
) -> str:
    """Add Narrow No-Break Space (U+202F) if absent and map it in Unicode cmaps."""
    codepoint = 0x202F
    cmap = font.getBestCmap()
    if cmap is None:
        raise ValueError("Font has no Unicode cmap subtable")
    if codepoint in cmap:
        return cmap[codepoint]

    space_glyph = cmap.get(0x0020)
    if space_glyph is None:
        raise ValueError("Base font has no space glyph (U+0020)")
    space_width = font["hmtx"][space_glyph][0]
    narrow_width = round(space_width * width_ratio)

    glyph_order = list(font.getGlyphOrder())
    if glyph_name not in glyph_order:
        glyph_order.append(glyph_name)
        font.setGlyphOrder(glyph_order)

    font["glyf"][glyph_name] = _create_empty_glyph()
    font["hmtx"][glyph_name] = (narrow_width, 0)

    for subtable in font["cmap"].tables:
        if subtable.isUnicode() and subtable.format in (4, 12):
            subtable.cmap[codepoint] = glyph_name

    if "GDEF" in font and font["GDEF"].table.GlyphClassDef is not None:
        class_defs = font["GDEF"].table.GlyphClassDef.classDefs
        if space_glyph in class_defs:
            class_defs[glyph_name] = class_defs[space_glyph]

    return glyph_name


def add_silent_and_keep_glyphs(
    font: TTFont,
    base_glyphs: Sequence[str],
    *,
    silent_suffix: str = SILENT_SUFFIX,
    keep_suffix: str = KEEP_SUFFIX,
) -> tuple[dict[str, str], dict[str, str]]:
    """Add composite ``.silent`` and empty ``.keep`` glyphs for each base glyph.

    Returns ``(base_to_silent, base_to_keep)`` ordered identically to ``base_glyphs``.
    """
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    glyph_order = list(font.getGlyphOrder())
    existing = set(glyph_order)

    base_to_silent: dict[str, str] = {}
    base_to_keep: dict[str, str] = {}
    new_glyphs: list[str] = []

    seen: set[str] = set()
    for base in base_glyphs:
        if base in seen:
            continue
        seen.add(base)
        if base not in glyf:
            raise KeyError(f"Base glyph {base!r} not found in glyf table")
        adv, lsb = hmtx[base]

        silent_name = f"{base}{silent_suffix}"
        keep_name = f"{base}{keep_suffix}"
        base_to_silent[base] = silent_name
        base_to_keep[base] = keep_name

        if silent_name not in existing:
            new_glyphs.append(silent_name)
            existing.add(silent_name)
        glyf[silent_name] = _create_composite_glyph(base)
        hmtx[silent_name] = (adv, lsb)

        if keep_name not in existing:
            new_glyphs.append(keep_name)
            existing.add(keep_name)
        glyf[keep_name] = _create_empty_glyph()
        hmtx[keep_name] = (adv, 0)

    if new_glyphs:
        glyph_order.extend(new_glyphs)
        font.setGlyphOrder(glyph_order)

    if "GDEF" in font and font["GDEF"].table.GlyphClassDef is not None:
        class_defs = font["GDEF"].table.GlyphClassDef.classDefs
        for base in seen:
            glyph_class = class_defs.get(base, 1)
            class_defs[base_to_silent[base]] = glyph_class
            class_defs[base_to_keep[base]] = glyph_class

    return base_to_silent, base_to_keep


def add_noliaison_spaces(
    font: TTFont,
    space_glyphs: Sequence[str],
    *,
    suffix: str = NOLIAISON_SUFFIX,
) -> dict[str, str]:
    """Add transient empty ``.noliaison`` space glyphs matching base widths."""
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    glyph_order = list(font.getGlyphOrder())
    existing = set(glyph_order)

    space_to_noliaison: dict[str, str] = {}
    new_glyphs: list[str] = []

    for base in space_glyphs:
        if base in space_to_noliaison:
            continue
        if base not in glyf:
            raise KeyError(f"Space glyph {base!r} not found in glyf table")
        adv, _ = hmtx[base]
        nl_name = f"{base}{suffix}"
        space_to_noliaison[base] = nl_name
        if nl_name not in existing:
            new_glyphs.append(nl_name)
            existing.add(nl_name)
        glyf[nl_name] = _create_empty_glyph()
        hmtx[nl_name] = (adv, 0)

    if new_glyphs:
        glyph_order.extend(new_glyphs)
        font.setGlyphOrder(glyph_order)

    if "GDEF" in font and font["GDEF"].table.GlyphClassDef is not None:
        class_defs = font["GDEF"].table.GlyphClassDef.classDefs
        for base, nl_name in space_to_noliaison.items():
            if base in class_defs:
                class_defs[nl_name] = class_defs[base]

    return space_to_noliaison


def measure_gsub_stats(font: TTFont) -> dict[str, Any]:
    """Compile ``GSUB`` in memory and report lookup/subtable/offset headroom stats."""
    table = font["GSUB"].table
    lookups = table.LookupList.Lookup
    subtable_count = 0
    ext_subtable_count = 0
    for lookup in lookups:
        for raw_sub in lookup.SubTable:
            subtable_count += 1
            if hasattr(raw_sub, "ExtSubTable"):
                ext_subtable_count += 1

    raw_bytes = font["GSUB"].compile(font)
    _, _, _, lookup_list_off = struct.unpack_from(">IHHH", raw_bytes, 0)
    (lookup_count,) = struct.unpack_from(">H", raw_bytes, lookup_list_off)
    lookup_offsets = [
        struct.unpack_from(">H", raw_bytes, lookup_list_off + 2 + 2 * i)[0]
        for i in range(lookup_count)
    ]
    max_lookup_off = max(lookup_offsets) if lookup_offsets else 0

    def _feat_indices(tag: str) -> list[int]:
        return sorted(
            {
                idx
                for rec in table.FeatureList.FeatureRecord
                if rec.FeatureTag == tag
                for idx in rec.Feature.LookupListIndex
            }
        )

    calt = _feat_indices("calt")
    rclt = _feat_indices("rclt")
    liga = _feat_indices("liga")
    min_liga = min(liga) if liga else None

    return {
        "lookup_count": lookup_count,
        "subtable_count": subtable_count,
        "extension_subtable_count": ext_subtable_count,
        "gsub_size_bytes": len(raw_bytes),
        "lookup_list_offset": lookup_list_off,
        "max_lookup_list_offset": max_lookup_off,
        "lookup_list_headroom": 65535 - max_lookup_off,
        "calt_before_liga": (max(calt) < min_liga) if (calt and min_liga is not None) else None,
        "rclt_before_liga": (max(rclt) < min_liga) if (rclt and min_liga is not None) else None,
        "post_format": font["post"].formatType if "post" in font else None,
    }


def build_colr_cpal(
    font: TTFont,
    base_to_silent: Mapping[str, str],
    palettes: Sequence[PaletteSpec] = DEFAULT_PALETTES,
) -> None:
    """Attach ``COLR`` v0 and ``CPAL`` v1 tables for ``.silent`` glyphs."""
    color_glyphs = {
        silent_name: [(base_name, 0)]
        for base_name, silent_name in base_to_silent.items()
    }
    font["COLR"] = buildCOLR(
        color_glyphs,
        version=0,
        glyphMap=font.getReverseGlyphMap(),
    )

    rgba_palettes = [[hex_rgba_to_floats(p.hex_rgba)] for p in palettes]
    palette_types = [p.flag for p in palettes]
    palette_labels = [p.label for p in palettes]

    cpal = buildCPAL(
        rgba_palettes,
        paletteTypes=palette_types,
        paletteLabels=palette_labels,
        paletteEntryLabels=["Silent letter"],
        nameTable=font["name"],
    )
    font["CPAL"] = cpal


def _unwrap_ext_subtable(subtable: Any) -> Any:
    return subtable.ExtSubTable if hasattr(subtable, "ExtSubTable") else subtable


def extend_gpos_for_silent(
    font: TTFont, base_to_silent: Mapping[str, str]
) -> dict[str, int]:
    """Extend ``GPOS`` PairPos (fmt 1 & 2) and MarkBasePos (fmt 1) for ``.silent`` glyphs."""
    stats = {
        "pairpos_fmt1_subtables": 0,
        "pairpos_fmt1_sets_added": 0,
        "pairpos_fmt1_values_added": 0,
        "pairpos_fmt2_subtables": 0,
        "pairpos_fmt2_cov_added": 0,
        "pairpos_fmt2_cls1_added": 0,
        "pairpos_fmt2_cls2_added": 0,
        "markbasepos_subtables": 0,
        "markbasepos_bases_added": 0,
    }
    if "GPOS" not in font:
        return stats

    glyph_map = font.getReverseGlyphMap()
    gpos = font["GPOS"].table
    if gpos.LookupList is None:
        return stats

    for lookup in gpos.LookupList.Lookup:
        for raw_sub in lookup.SubTable:
            sub = _unwrap_ext_subtable(raw_sub)
            sub_type = type(sub).__name__

            if sub_type == "PairPos" and sub.Format == 1:
                stats["pairpos_fmt1_subtables"] += 1
                # Step 1: add g2.silent inside every existing PairSet first so
                # cloned PairSets in Step 2 also include (g1.silent, g2.silent).
                for pair_set in sub.PairSet:
                    existing_seconds = {pvr.SecondGlyph for pvr in pair_set.PairValueRecord}
                    new_records = []
                    for pvr in pair_set.PairValueRecord:
                        silent_second = base_to_silent.get(pvr.SecondGlyph)
                        if silent_second and silent_second not in existing_seconds:
                            dup_pvr = copy.deepcopy(pvr)
                            dup_pvr.SecondGlyph = silent_second
                            new_records.append(dup_pvr)
                            existing_seconds.add(silent_second)
                    if new_records:
                        pair_set.PairValueRecord.extend(new_records)
                        pair_set.PairValueRecord.sort(
                            key=lambda r: glyph_map[r.SecondGlyph]
                        )
                        pair_set.PairValueCount = len(pair_set.PairValueRecord)
                        stats["pairpos_fmt1_values_added"] += len(new_records)

                # Step 2: duplicate PairSet entries for g1.silent.
                cov_glyphs = sub.Coverage.glyphs
                existing_firsts = set(cov_glyphs)
                entries = list(zip(cov_glyphs, sub.PairSet))
                added_sets = 0
                for first_glyph, pair_set in entries:
                    silent_first = base_to_silent.get(first_glyph)
                    if silent_first and silent_first not in existing_firsts:
                        entries.append((silent_first, copy.deepcopy(pair_set)))
                        existing_firsts.add(silent_first)
                        added_sets += 1
                if added_sets:
                    entries.sort(key=lambda item: glyph_map[item[0]])
                    sub.Coverage.glyphs = [g for g, _ in entries]
                    sub.PairSet = [ps for _, ps in entries]
                    sub.PairSetCount = len(entries)
                    stats["pairpos_fmt1_sets_added"] += added_sets

            elif sub_type == "PairPos" and sub.Format == 2:
                stats["pairpos_fmt2_subtables"] += 1
                cov_glyphs = sub.Coverage.glyphs
                cov_set = set(cov_glyphs)
                cov_added = []
                for g in list(cov_glyphs):
                    sg = base_to_silent.get(g)
                    if sg and sg not in cov_set:
                        cov_added.append(sg)
                        cov_set.add(sg)
                if cov_added:
                    cov_glyphs.extend(cov_added)
                    cov_glyphs.sort(key=lambda g: glyph_map[g])
                    stats["pairpos_fmt2_cov_added"] += len(cov_added)

                c1 = sub.ClassDef1.classDefs
                c1_added = 0
                for base, silent in base_to_silent.items():
                    if base in c1 and silent not in c1:
                        c1[silent] = c1[base]
                        c1_added += 1
                stats["pairpos_fmt2_cls1_added"] += c1_added

                c2 = sub.ClassDef2.classDefs
                c2_added = 0
                for base, silent in base_to_silent.items():
                    if base in c2 and silent not in c2:
                        c2[silent] = c2[base]
                        c2_added += 1
                stats["pairpos_fmt2_cls2_added"] += c2_added

            elif sub_type == "MarkBasePos" and sub.Format == 1:
                stats["markbasepos_subtables"] += 1
                base_cov = sub.BaseCoverage.glyphs
                existing_bases = set(base_cov)
                base_records = sub.BaseArray.BaseRecord
                entries = list(zip(base_cov, base_records))
                added_bases = 0
                for base_glyph, base_rec in entries:
                    silent_base = base_to_silent.get(base_glyph)
                    if silent_base and silent_base not in existing_bases:
                        entries.append((silent_base, copy.deepcopy(base_rec)))
                        existing_bases.add(silent_base)
                        added_bases += 1
                if added_bases:
                    entries.sort(key=lambda item: glyph_map[item[0]])
                    sub.BaseCoverage.glyphs = [g for g, _ in entries]
                    sub.BaseArray.BaseRecord = [rec for _, rec in entries]
                    sub.BaseArray.BaseCount = len(entries)
                    stats["markbasepos_bases_added"] += added_bases

    return stats


def _remap_nested_lookup_indices(
    lookup: Any, old_to_new: Mapping[int, int]
) -> None:
    """Remap SubstLookupRecord indices inside Type 5/6 (and Extension Type 7)."""
    for raw_sub in lookup.SubTable:
        sub = _unwrap_ext_subtable(raw_sub)
        sub_type = type(sub).__name__
        if sub_type == "ContextSubst":
            if sub.Format == 1:
                for rule_set in sub.SubRuleSet:
                    if rule_set is None:
                        continue
                    for rule in rule_set.SubRule:
                        for rec in rule.SubstLookupRecord:
                            rec.LookupListIndex = old_to_new[rec.LookupListIndex]
            elif sub.Format == 2:
                for rule_set in sub.SubClassSet:
                    if rule_set is None:
                        continue
                    for rule in rule_set.SubClassRule:
                        for rec in rule.SubstLookupRecord:
                            rec.LookupListIndex = old_to_new[rec.LookupListIndex]
            elif sub.Format == 3:
                for rec in sub.SubstLookupRecord:
                    rec.LookupListIndex = old_to_new[rec.LookupListIndex]
        elif sub_type == "ChainContextSubst":
            if sub.Format == 1:
                for rule_set in sub.ChainSubRuleSet:
                    if rule_set is None:
                        continue
                    for rule in rule_set.ChainSubRule:
                        for rec in rule.SubstLookupRecord:
                            rec.LookupListIndex = old_to_new[rec.LookupListIndex]
            elif sub.Format == 2:
                for rule_set in sub.ChainSubClassSet:
                    if rule_set is None:
                        continue
                    for rule in rule_set.ChainSubClassRule:
                        for rec in rule.SubstLookupRecord:
                            rec.LookupListIndex = old_to_new[rec.LookupListIndex]
            elif sub.Format == 3:
                for rec in sub.SubstLookupRecord:
                    rec.LookupListIndex = old_to_new[rec.LookupListIndex]


def compile_gsub_before_liga(
    font: TTFont,
    fea_text: str,
    *,
    before_features: Sequence[str] = ("dlig", "liga"),
    feature_tags: Sequence[str] = ("calt", "rclt"),
    attach_all_latn_langs: bool = True,
) -> dict[str, Any]:
    """Compile FEA rules into ``GSUB`` and insert them before ``liga`` without
    discarding existing base-font ``GSUB`` features (``ccmp``, ``locl``, ``liga``,
    ``ss01``-``ss11``, etc.).
    """
    orig_gsub = font["GSUB"]
    orig_table = orig_gsub.table
    orig_lookups = list(orig_table.LookupList.Lookup)
    old_lookup_count = len(orig_lookups)

    # Identify insertion point strictly before existing liga/dlig lookups.
    before_indices: list[int] = []
    for feat_rec in orig_table.FeatureList.FeatureRecord:
        if feat_rec.FeatureTag in before_features:
            before_indices.extend(feat_rec.Feature.LookupListIndex)
    insert_at = min(before_indices) if before_indices else old_lookup_count

    # feaLib replaces font["GSUB"] wholesale; detach orig_gsub first so it is
    # never mutated, compile into a fresh GSUB table, then merge cleanly.
    del font["GSUB"]
    try:
        addOpenTypeFeaturesFromString(font, fea_text, tables=["GSUB"])
        new_table = font["GSUB"].table
    finally:
        font["GSUB"] = orig_gsub

    new_lookups = list(new_table.LookupList.Lookup)
    added_count = len(new_lookups)
    if added_count <= 0:
        raise ValueError("FEA compilation added zero GSUB lookups")

    orig_to_merged = {
        idx: (idx if idx < insert_at else idx + added_count)
        for idx in range(old_lookup_count)
    }
    new_to_merged = {idx: insert_at + idx for idx in range(added_count)}

    # Remap nested contextual lookup references before combining.
    for lookup in orig_lookups:
        _remap_nested_lookup_indices(lookup, orig_to_merged)
    for lookup in new_lookups:
        _remap_nested_lookup_indices(lookup, new_to_merged)

    # Remap existing feature lookup lists.
    for feat_rec in orig_table.FeatureList.FeatureRecord:
        feat_rec.Feature.LookupListIndex = sorted(
            orig_to_merged[idx] for idx in feat_rec.Feature.LookupListIndex
        )
        feat_rec.Feature.LookupCount = len(feat_rec.Feature.LookupListIndex)

    # Combine LookupList with new lookups inserted at insert_at.
    combined_lookups = orig_lookups[:insert_at] + new_lookups + orig_lookups[insert_at:]
    orig_table.LookupList.Lookup = combined_lookups
    orig_table.LookupList.LookupCount = len(combined_lookups)

    # Merge new feature records (append new tags) and attach them before sorting.
    target_feat_indices: list[int] = []
    for new_feat_rec in new_table.FeatureList.FeatureRecord:
        remapped = sorted(
            new_to_merged[idx] for idx in new_feat_rec.Feature.LookupListIndex
        )
        new_feat_rec.Feature.LookupListIndex = remapped
        new_feat_rec.Feature.LookupCount = len(remapped)
        feat_idx = len(orig_table.FeatureList.FeatureRecord)
        orig_table.FeatureList.FeatureRecord.append(new_feat_rec)
        if new_feat_rec.FeatureTag in feature_tags:
            target_feat_indices.append(feat_idx)
    orig_table.FeatureList.FeatureCount = len(orig_table.FeatureList.FeatureRecord)

    # Attach newly added calt/rclt features to DFLT and latn language systems.
    if target_feat_indices:
        for script_rec in orig_table.ScriptList.ScriptRecord:
            if script_rec.ScriptTag not in ("DFLT", "latn"):
                continue
            lang_tables = []
            if script_rec.Script.DefaultLangSys is not None:
                lang_tables.append(script_rec.Script.DefaultLangSys)
            if attach_all_latn_langs:
                for lang_rec in script_rec.Script.LangSysRecord:
                    lang_tables.append(lang_rec.LangSys)
            for lang_sys in lang_tables:
                merged = sorted(set(lang_sys.FeatureIndex) | set(target_feat_indices))
                lang_sys.FeatureIndex = merged
                lang_sys.FeatureCount = len(merged)

    # Keep FeatureList sorted alphabetically by FeatureTag (OpenType requirement),
    # stably preserving relative order of repeated tags such as locl.
    indexed_feats = sorted(
        enumerate(orig_table.FeatureList.FeatureRecord),
        key=lambda item: item[1].FeatureTag,
    )
    old_feat_to_new = {
        old_idx: new_idx for new_idx, (old_idx, _) in enumerate(indexed_feats)
    }
    orig_table.FeatureList.FeatureRecord = [rec for _, rec in indexed_feats]
    for script_rec in orig_table.ScriptList.ScriptRecord:
        lang_tables = []
        if script_rec.Script.DefaultLangSys is not None:
            lang_tables.append(script_rec.Script.DefaultLangSys)
        for lang_rec in script_rec.Script.LangSysRecord:
            lang_tables.append(lang_rec.LangSys)
        for lang_sys in lang_tables:
            remapped_feats = sorted(
                old_feat_to_new[idx] for idx in lang_sys.FeatureIndex
            )
            lang_sys.FeatureIndex = remapped_feats
            lang_sys.FeatureCount = len(remapped_feats)

    liga_after = [
        idx
        for feat_rec in orig_table.FeatureList.FeatureRecord
        if feat_rec.FeatureTag == "liga"
        for idx in feat_rec.Feature.LookupListIndex
    ]
    calt_after = [
        idx
        for feat_rec in orig_table.FeatureList.FeatureRecord
        if feat_rec.FeatureTag in feature_tags
        for idx in feat_rec.Feature.LookupListIndex
    ]

    return {
        "old_lookup_count": old_lookup_count,
        "new_lookup_count": len(combined_lookups),
        "added_lookups": added_count,
        "inserted_at": insert_at,
        "feature_lookups": sorted(set(calt_after)),
        "liga_lookups": sorted(set(liga_after)),
        "feature_count": orig_table.FeatureList.FeatureCount,
    }


def update_name_table(
    font: TTFont,
    *,
    family: str = "Muet Sans",
    subfamily: str = "Regular",
    version: str = "0.1.0",
    vendor: str = "MUET",
) -> None:
    """Rebrand font metadata to Muet Sans while preserving SIL OFL 1.1 attribution."""
    name_table = font["name"]
    ps_name = f"{family.replace(' ', '')}-{subfamily.replace(' ', '')}"
    full_name = f"{family} {subfamily}"
    unique_id = f"{version};{vendor};{ps_name}"
    copyright_str = (
        "Copyright 2026 Muet Sans Authors. "
        "Based on Geist: Copyright 2024 The Geist Project Authors "
        "(https://github.com/vercel/geist-font)"
    )

    updates = {
        0: copyright_str,
        1: family,
        2: subfamily,
        3: unique_id,
        4: full_name,
        5: f"Version {version}",
        6: ps_name,
        8: "Muet Sans Authors (based on Geist by Basement.studio & Vercel)",
        9: "Muet Sans Authors (based on Geist by Basement.studio)",
        11: "https://github.com/vercel/geist-font",
        12: "https://github.com/vercel/geist-font",
    }
    for name_id, value in updates.items():
        name_table.setName(value, name_id, 3, 1, 0x0409)

    # Set head.fontRevision from major.minor if parseable.
    parts = version.split(".")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        major = int(parts[0])
        minor_str = parts[1].ljust(3, "0")[:3]
        font["head"].fontRevision = float(f"{major}.{minor_str}")

    if "OS/2" in font:
        font["OS/2"].achVendID = vendor[:4].ljust(4)


def save_and_verify_fonts(
    font: TTFont,
    ttf_path: Path,
    woff2_path: Path | None = None,
) -> tuple[int, int | None]:
    """Save TTF (and optional WOFF2), then reload both to verify binary integrity."""
    ttf_path.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = None
    font.save(ttf_path)

    reloaded_ttf = TTFont(ttf_path)
    required = {"COLR", "CPAL", "GSUB", "GPOS", "glyf", "hmtx", "cmap", "name"}
    missing = required - set(reloaded_ttf.keys())
    if missing:
        raise RuntimeError(f"Saved TTF missing required tables: {sorted(missing)}")
    reloaded_ttf.close()
    ttf_size = ttf_path.stat().st_size

    woff2_size: int | None = None
    if woff2_path is not None:
        woff2_path.parent.mkdir(parents=True, exist_ok=True)
        # Re-open from the clean saved TTF so flavor='woff2' serializes cleanly.
        woff_font = TTFont(ttf_path)
        woff_font.flavor = "woff2"
        woff_font.save(woff2_path)
        woff_font.close()

        reloaded_woff2 = TTFont(woff2_path)
        missing_w = required - set(reloaded_woff2.keys())
        if missing_w:
            raise RuntimeError(
                f"Saved WOFF2 missing required tables: {sorted(missing_w)}"
            )
        reloaded_woff2.close()
        woff2_size = woff2_path.stat().st_size

    return ttf_size, woff2_size
