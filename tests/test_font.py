"""Automated SFNT integrity, HarfBuzz shaping, and gold linguistic tests for Muet Sans."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import unittest
from collections import defaultdict
from pathlib import Path

from fontTools.ttLib import TTFont

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TTF = REPO_ROOT / "dist" / "MuetSans-Regular.ttf"
DEFAULT_WOFF2 = REPO_ROOT / "dist" / "MuetSans-Regular.woff2"
DEFAULT_BASE_TTF = REPO_ROOT / "data" / "raw" / "Geist-Regular.ttf"
GOLD_SUITE_PATH = REPO_ROOT / "data" / "curated" / "gold_test_cases.json"


def _resolve_hb_shape() -> str:
    found = shutil.which("hb-shape")
    if found:
        return found
    fallback = Path("/opt/homebrew/bin/hb-shape")
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError("hb-shape binary not found in PATH or /opt/homebrew/bin")


def _resolve_font_paths() -> tuple[Path, Path]:
    ttf_env = os.environ.get("MUET_SANS_TTF")
    woff2_env = os.environ.get("MUET_SANS_WOFF2")
    ttf_path = Path(ttf_env) if ttf_env else DEFAULT_TTF
    if woff2_env:
        woff2_path = Path(woff2_env)
    elif ttf_env:
        woff2_path = ttf_path.with_suffix(".woff2")
    else:
        woff2_path = DEFAULT_WOFF2
    return ttf_path, woff2_path


def _resolve_base_font_path() -> Path:
    base_env = os.environ.get("MUET_SANS_BASE_TTF")
    return Path(base_env) if base_env else DEFAULT_BASE_TTF


def run_hb_shape_batch(
    font_path: Path,
    texts: list[str],
    *,
    extra_args: list[str] | None = None,
) -> list[list[dict]]:
    """Shape newline-delimited strings in a single ``hb-shape`` invocation."""
    if not texts:
        return []
    hb_shape = _resolve_hb_shape()
    cmd = [hb_shape, str(font_path), "--output-format=json"]
    if extra_args:
        cmd.extend(extra_args)
    payload = "\n".join(texts) + "\n"
    proc = subprocess.run(
        cmd,
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    lines = proc.stdout.splitlines()
    if len(lines) != len(texts):
        raise RuntimeError(
            f"Expected {len(texts)} lines from hb-shape, got {len(lines)}"
        )
    return [json.loads(line) for line in lines]


def extract_silent_indices(shaped_glyphs: list[dict], text: str) -> set[int]:
    """Reconstruct silent character indices from HarfBuzz cluster IDs.

    Works accurately even when ``liga`` merges ``f+i`` or ``f+l`` because
    ``.silent`` substitutions happen in ``calt``/``rclt`` before ``liga``, so
    any ``.silent`` glyph stays unligated with its exact cluster codepoint index.
    """
    silent: set[int] = set()
    text_len = len(text)
    for item in shaped_glyphs:
        if item["g"].endswith(".silent"):
            cl = int(item["cl"])
            if 0 <= cl < text_len:
                silent.add(cl)
    return silent


def format_bracketed(text: str, indices: set[int]) -> str:
    """Format ``text`` using ``[c]`` notation for ``indices``."""
    return "".join(f"[{ch}]" if i in indices else ch for i, ch in enumerate(text))


class TestMuetSansFont(unittest.TestCase):
    """Comprehensive verification suite for the compiled Muet Sans font."""

    ttf_path: Path
    woff2_path: Path
    base_ttf_path: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.ttf_path, cls.woff2_path = _resolve_font_paths()
        cls.base_ttf_path = _resolve_base_font_path()
        if not cls.ttf_path.exists():
            raise FileNotFoundError(
                f"Target TTF not found: {cls.ttf_path} "
                "(set MUET_SANS_TTF or build dist/MuetSans-Regular.ttf first)"
            )
        if not cls.woff2_path.exists():
            raise FileNotFoundError(
                f"Target WOFF2 not found: {cls.woff2_path} "
                "(set MUET_SANS_WOFF2 or build dist/MuetSans-Regular.woff2 first)"
            )

    def test_01_sfnt_and_opentype_integrity(self) -> None:
        """Verify TTF/WOFF2 load cleanly and satisfy COLR/CPAL/GSUB/cmap/name/size invariants."""
        ttf_size = self.ttf_path.stat().st_size
        woff2_size = self.woff2_path.stat().st_size
        self.assertLess(ttf_size, 500 * 1024, f"TTF too large: {ttf_size} bytes")
        self.assertLess(woff2_size, 180 * 1024, f"WOFF2 too large: {woff2_size} bytes")

        ttf = TTFont(self.ttf_path)
        woff2 = TTFont(self.woff2_path)
        try:
            self.assertEqual(woff2.flavor, "woff2")
            for label, font in (("TTF", ttf), ("WOFF2", woff2)):
                for tag in ("COLR", "CPAL", "GSUB", "GPOS", "glyf", "hmtx", "cmap", "name"):
                    self.assertIn(tag, font, f"{label} missing table {tag}")

            # COLR v0 invariants
            colr = ttf["COLR"]
            self.assertEqual(colr.version, 0, "Expected COLR version 0")
            silent_glyphs = [g for g in ttf.getGlyphOrder() if g.endswith(".silent")]
            self.assertGreaterEqual(len(silent_glyphs), 84)
            self.assertEqual(set(colr.ColorLayers.keys()), set(silent_glyphs))

            rev_map = ttf.getReverseGlyphMap()
            colr_base_gids = [rev_map[g] for g in colr.ColorLayers.keys()]
            self.assertEqual(
                colr_base_gids,
                sorted(colr_base_gids),
                "COLR BaseGlyphRecords must be sorted by glyph ID",
            )
            for sg, layers in colr.ColorLayers.items():
                self.assertEqual(len(layers), 1, f"Expected 1 layer for {sg}")
                self.assertEqual(layers[0].name, sg[: -len(".silent")])
                self.assertEqual(layers[0].colorID, 0)

            # CPAL v1 invariants
            cpal = ttf["CPAL"]
            self.assertEqual(cpal.version, 1, "Expected CPAL version 1")
            self.assertEqual(len(cpal.palettes), 3, "Expected 3 CPAL palettes")
            self.assertEqual(
                list(cpal.paletteTypes),
                [0x0000, 0x0001, 0x0002],
                "Expected [normal, light (0x0001), dark (0x0002)] palette flags",
            )
            for idx, palette in enumerate(cpal.palettes):
                self.assertGreaterEqual(len(palette), 1)
                self.assertGreater(palette[0].alpha, 0, f"Palette {idx} alpha is 0")
                self.assertLess(palette[0].alpha, 255, f"Palette {idx} is opaque")

            # GSUB feature attachment & lookup ordering before liga
            gsub = ttf["GSUB"].table
            feat_records = gsub.FeatureList.FeatureRecord
            script_tags_seen = {}
            for srec in gsub.ScriptList.ScriptRecord:
                if srec.ScriptTag in ("DFLT", "latn"):
                    self.assertIsNotNone(
                        srec.Script.DefaultLangSys,
                        f"{srec.ScriptTag} missing DefaultLangSys",
                    )
                    tags = {
                        feat_records[idx].FeatureTag
                        for idx in srec.Script.DefaultLangSys.FeatureIndex
                    }
                    script_tags_seen[srec.ScriptTag] = tags
            self.assertIn("DFLT", script_tags_seen)
            self.assertIn("latn", script_tags_seen)
            for stag, tags in script_tags_seen.items():
                self.assertIn("calt", tags, f"calt missing from {stag} DefaultLangSys")
                self.assertIn("rclt", tags, f"rclt missing from {stag} DefaultLangSys")

            calt_lookups = [
                idx
                for frec in feat_records
                if frec.FeatureTag == "calt"
                for idx in frec.Feature.LookupListIndex
            ]
            rclt_lookups = [
                idx
                for frec in feat_records
                if frec.FeatureTag == "rclt"
                for idx in frec.Feature.LookupListIndex
            ]
            liga_lookups = [
                idx
                for frec in feat_records
                if frec.FeatureTag == "liga"
                for idx in frec.Feature.LookupListIndex
            ]
            self.assertTrue(calt_lookups, "calt has no lookups")
            self.assertTrue(rclt_lookups, "rclt has no lookups")
            if liga_lookups:
                self.assertLess(
                    max(calt_lookups + rclt_lookups),
                    min(liga_lookups),
                    "calt/rclt lookups must strictly precede liga lookups",
                )

            # U+202F mapped in cmap
            cmap = ttf.getBestCmap()
            self.assertIsNotNone(cmap)
            self.assertIn(0x202F, cmap, "U+202F (uni202F) missing from cmap")
            nbsp_glyph = cmap[0x202F]
            space_glyph = cmap[0x0020]
            self.assertGreater(ttf["hmtx"][nbsp_glyph][0], 0)
            self.assertLess(ttf["hmtx"][nbsp_glyph][0], ttf["hmtx"][space_glyph][0])

            # Name table branding & OFL attribution
            name_tbl = ttf["name"]
            family = name_tbl.getName(1, 3, 1, 0x0409)
            ps_name = name_tbl.getName(6, 3, 1, 0x0409)
            copyright_rec = name_tbl.getName(0, 3, 1, 0x0409)
            license_rec = name_tbl.getName(13, 3, 1, 0x0409)
            self.assertIsNotNone(family)
            self.assertIsNotNone(ps_name)
            self.assertIsNotNone(copyright_rec)
            self.assertEqual(family.toUnicode(), "Muet Sans")
            self.assertEqual(ps_name.toUnicode(), "MuetSans-Regular")
            copyright_str = copyright_rec.toUnicode()
            license_str = license_rec.toUnicode() if license_rec else ""
            self.assertIn("geist", copyright_str.lower())
            combined_legal = f"{copyright_str} {license_str}".lower()
            self.assertTrue(
                "ofl" in combined_legal or "open font license" in combined_legal,
                f"Expected OFL attribution in name table, got: {combined_legal!r}",
            )
        finally:
            ttf.close()
            woff2.close()

    def test_02_zero_kerning_drift_and_feature_toggle(self) -> None:
        """Verify 0 units X-advance / kerning drift vs Geist-Regular and clean feature toggle."""
        if not self.base_ttf_path.exists():
            self.skipTest(f"Base font not found: {self.base_ttf_path}")

        test_strings = [
            "Les hommes parlent. AVATAR To Va. L’été, « bonjour » !",
            "Quatre fils, les grands hôpitaux, l'oiseau et le théâtre.",
        ]
        base_shaped = run_hb_shape_batch(self.base_ttf_path, test_strings)
        muet_shaped = run_hb_shape_batch(self.ttf_path, test_strings)
        disabled_shaped = run_hb_shape_batch(
            self.ttf_path, test_strings, extra_args=["--features=-calt,-rclt"]
        )

        for text, base_g, muet_g, off_g in zip(
            test_strings, base_shaped, muet_shaped, disabled_shaped
        ):
            base_total = sum(g["ax"] for g in base_g)
            muet_total = sum(g["ax"] for g in muet_g)
            self.assertEqual(
                muet_total,
                base_total,
                f"Total X advance drift on {text!r}: base={base_total}, muet={muet_total}",
            )
            self.assertEqual(
                len(muet_g),
                len(base_g),
                f"Glyph count mismatch on {text!r}: base={len(base_g)}, muet={len(muet_g)}",
            )
            per_glyph_diffs = [
                (i, b["g"], m["g"], b["ax"], m["ax"], b["dx"], m["dx"], b["dy"], m["dy"])
                for i, (b, m) in enumerate(zip(base_g, muet_g))
                if b["ax"] != m["ax"] or b["dx"] != m["dx"] or b["dy"] != m["dy"]
            ]
            self.assertEqual(
                per_glyph_diffs,
                [],
                f"Per-glyph positioning drift on {text!r}: {per_glyph_diffs}",
            )

            # Disabling calt and rclt must restore base glyphs completely.
            self.assertEqual(
                [g["g"] for g in off_g],
                [g["g"] for g in base_g],
                f"Disabling calt/rclt did not restore base glyphs on {text!r}",
            )
            self.assertFalse(
                any(g["g"].endswith(".silent") for g in off_g),
                f"Found .silent glyphs with -calt,-rclt on {text!r}",
            )

    def test_03_incremental_live_typing_safety(self) -> None:
        """Verify HB_GLYPH_FLAG_UNSAFE_TO_BREAK (fl & 1) is set inside words."""
        shaped = run_hb_shape_batch(
            self.ttf_path,
            ["parlent", "Les hommes"],
            extra_args=["--show-flags"],
        )
        parlent_glyphs, les_hommes_glyphs = shaped

        # Every non-initial letter in "parlent" must be UNSAFE_TO_BREAK.
        self.assertEqual(len(parlent_glyphs), len("parlent"))
        for idx in range(1, len("parlent")):
            fl = parlent_glyphs[idx].get("fl", 0)
            self.assertTrue(
                fl & 1,
                f"Expected UNSAFE_TO_BREAK (fl & 1) at index {idx} of 'parlent', got {parlent_glyphs[idx]}",
            )

        # In "Les hommes", non-initial letters of both words must be UNSAFE_TO_BREAK.
        self.assertEqual(len(les_hommes_glyphs), len("Les hommes"))
        for idx in (1, 2, 5, 6, 7, 8, 9):
            fl = les_hommes_glyphs[idx].get("fl", 0)
            self.assertTrue(
                fl & 1,
                f"Expected UNSAFE_TO_BREAK (fl & 1) at index {idx} of 'Les hommes', got {les_hommes_glyphs[idx]}",
            )

    def test_04_no_leftover_transient_glyphs(self) -> None:
        """Assert zero .keep or .noliaison glyphs survive shaping on the gold suite."""
        with GOLD_SUITE_PATH.open(encoding="utf-8") as fh:
            gold = json.load(fh)
        cases = gold.get("words", []) + gold.get("sentences", [])
        texts = [c["plain"] for c in cases]
        shaped_all = run_hb_shape_batch(self.ttf_path, texts)

        leftovers = []
        for text, glyphs in zip(texts, shaped_all):
            bad = [
                g["g"]
                for g in glyphs
                if ".keep" in g["g"] or ".noliaison" in g["g"]
            ]
            if bad:
                leftovers.append((text, bad))
        self.assertEqual(leftovers, [], f"Leftover transient glyphs found: {leftovers}")

    def test_05_gold_linguistic_suite(self) -> None:
        """Evaluate all gold words and sentences in one batched hb-shape call."""
        with GOLD_SUITE_PATH.open(encoding="utf-8") as fh:
            gold = json.load(fh)

        word_cases = gold.get("words", [])
        sent_cases = gold.get("sentences", [])
        all_cases = [
            ("word", c) for c in word_cases
        ] + [
            ("sentence", c) for c in sent_cases
        ]
        texts = [c["plain"] for _, c in all_cases]
        shaped_all = run_hb_shape_batch(self.ttf_path, texts)

        tp = fp = fn = tn = 0
        exact_words = 0
        exact_sents = 0
        cat_stats: dict[str, dict[str, int]] = defaultdict(
            lambda: {"cases": 0, "exact": 0, "tp": 0, "fp": 0, "fn": 0, "tn": 0}
        )
        failures: list[tuple[str, str, str, str]] = []

        for (kind, case), glyphs in zip(all_cases, shaped_all):
            text = case["plain"]
            cat = case["category"]
            expected = set(case["silent_indices"])
            predicted = extract_silent_indices(glyphs, text)

            c_tp = len(expected & predicted)
            c_fp = len(predicted - expected)
            c_fn = len(expected - predicted)
            c_tn = len(text) - c_tp - c_fp - c_fn

            tp += c_tp
            fp += c_fp
            fn += c_fn
            tn += c_tn

            is_exact = expected == predicted
            if kind == "word" and is_exact:
                exact_words += 1
            elif kind == "sentence" and is_exact:
                exact_sents += 1

            st = cat_stats[cat]
            st["cases"] += 1
            st["exact"] += int(is_exact)
            st["tp"] += c_tp
            st["fp"] += c_fp
            st["fn"] += c_fn
            st["tn"] += c_tn

            if not is_exact:
                failures.append(
                    (kind, cat, case["annotated"], format_bracketed(text, predicted))
                )

        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        total_cases = len(all_cases)
        total_exact = exact_words + exact_sents

        lines = [
            "",
            f"=== Gold Linguistic Suite ({self.ttf_path.name}) ===",
            f"Cases: {total_cases} ({len(word_cases)} words, {len(sent_cases)} sentences)",
            f"Exact match: {total_exact}/{total_cases} ({total_exact / total_cases:.2%}) "
            f"[words: {exact_words}/{len(word_cases)} ({exact_words / len(word_cases):.2%}), "
            f"sentences: {exact_sents}/{len(sent_cases)} ({exact_sents / len(sent_cases):.2%})]",
            f"Char-level: Precision={precision:.2%}  Recall={recall:.2%}  F1={f1:.2%}  "
            f"FPR={fpr:.3%}  (TP={tp}, FP={fp}, FN={fn}, TN={tn})",
            "Per-category breakdown:",
        ]
        for cat in sorted(cat_stats):
            st = cat_stats[cat]
            p = st["tp"] / (st["tp"] + st["fp"]) if (st["tp"] + st["fp"]) else 1.0
            r = st["tp"] / (st["tp"] + st["fn"]) if (st["tp"] + st["fn"]) else 1.0
            lines.append(
                f"  {cat:22s} exact={st['exact']:2d}/{st['cases']:2d}  "
                f"P={p:6.2%}  R={r:6.2%}  (TP={st['tp']}, FP={st['fp']}, FN={st['fn']})"
            )
        if failures:
            lines.append(f"Failing cases ({len(failures)}):")
            for kind, cat, exp_ann, pred_ann in failures[:40]:
                lines.append(f"  [{kind}:{cat}] exp={exp_ann!r}  got={pred_ann!r}")
            if len(failures) > 40:
                lines.append(f"  ... and {len(failures) - 40} more")
        print("\n".join(lines))

        self.assertGreaterEqual(
            precision,
            0.95,
            f"Gold suite character precision {precision:.2%} < 95.00%",
        )

    def test_06_shaping_latency_benchmark(self) -> None:
        """Shape 1,000 lines of French text via hb-shape in < 3.0 seconds."""
        with GOLD_SUITE_PATH.open(encoding="utf-8") as fh:
            gold = json.load(fh)
        sample_sents = [c["plain"] for c in gold.get("sentences", [])]
        self.assertTrue(sample_sents)
        lines_1000 = [sample_sents[i % len(sample_sents)] for i in range(1000)]

        t0 = time.perf_counter()
        shaped = run_hb_shape_batch(self.ttf_path, lines_1000)
        elapsed = time.perf_counter() - t0
        self.assertEqual(len(shaped), 1000)
        print(f"\nShaping latency (1,000 French sentences): {elapsed:.3f}s")
        self.assertLess(
            elapsed,
            3.0,
            f"Shaping 1,000 lines took {elapsed:.3f}s (limit 3.000s)",
        )

    def test_07_coretext_shaper_parity(self) -> None:
        """Verify 100% glyph and advance parity between HarfBuzz OT and Apple CoreText when available."""
        shapers = subprocess.run(
            [_resolve_hb_shape(), "--list-shapers"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.splitlines()
        if "coretext" not in {s.strip() for s in shapers}:
            self.skipTest("CoreText shaper not available on this platform")

        with GOLD_SUITE_PATH.open(encoding="utf-8") as fh:
            gold = json.load(fh)
        texts = [c["plain"] for c in gold.get("sentences", [])] + [
            c["plain"] for c in gold.get("words", [])
        ]
        ot_out = run_hb_shape_batch(self.ttf_path, texts, extra_args=["--shaper=ot"])
        ct_out = run_hb_shape_batch(self.ttf_path, texts, extra_args=["--shaper=coretext"])
        diffs = [
            (t, a, b)
            for t, a, b in zip(texts, ot_out, ct_out)
            if a != b
        ]
        self.assertEqual(
            diffs,
            [],
            f"HarfBuzz OT vs CoreText mismatch on {len(diffs)}/{len(texts)} cases: {diffs[:3]}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
