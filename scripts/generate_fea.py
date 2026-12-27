"""Full French OpenType FEA rule compiler for Muet Sans.

Generates a 6-stage ``GSUB`` feature script (bound to ``calt`` and ``rclt``,
compiled strictly before ``liga``) from curated JSON data in ``data/curated/``.

Stages:
  0. ``mark_ident_unsafe`` — Identity no-op contextual rules on adjacent French
     letters (and across spaces) so incremental shaping in editable controls
     reshapes whole words and liaisons on every keystroke.
  1. ``protect_exceptions`` — Protects exception letters as transient ``.keep``
     glyphs (compass ``l'est``/``d'est``/``nord-est``/``sud-est``, inverted
     ``-t-``, ``vingt-``, ``peut-être``, ``aujourd'hui``, ``six``/``dix``,
     ``pronounced_finals.json`` singular + plural protections and safe suffixes,
     monosyllabic ``e``/``-es`` clitics, and ``ent_verbs`` exceptions/homographs).
  2. ``force_silent`` — Fades curated word-level and stem-level internal/final
     silent letters, contextual ``ils``/``elles`` + homograph ``-ent`` verbs,
     verified 3pl ``-ent`` suffixes, and explicit ``-ent`` verbs.
  3. ``general_silent`` — Protects ``ch``/``ph``/``sh`` digraph ``h`` right
     before fading remaining ``h``, word-final ``s``/``t``/``d``/``x``/``z``/
     ``p``/``g``, final ``-nc``, pre-``s`` clusters (``-ts``/``-ds``/``-ps``/
     ``-gs``/``-ncs``/``-ers``), singular ``-er``, final ``e``, and final ``-es``.
  4. ``liaison_unfade`` — Marks spaces before ``h aspiré`` / non-liaison vowel
     words as transient ``.noliaison`` spaces, fades ``x`` of ``six``/``dix``
     before consonants or ``.noliaison`` spaces, and restores final silent
     consonants of liaison trigger words before ``@SPACE`` + vowel / ``h muet``.
  5. ``normalize_transient`` — Restores all ``.keep`` glyphs and ``.noliaison``
     spaces back to their base glyphs.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from fontTools.ttLib import TTFont

try:
    from scripts.font_ops import (
        DEFAULT_BASE_FONT,
        FRENCH_LETTERS,
        FRENCH_LOWER_ACCENTED,
        FRENCH_LOWER_ASCII,
        add_noliaison_spaces,
        add_silent_and_keep_glyphs,
        get_french_glyph_map,
    )
except ImportError:  # pragma: no cover - direct script execution fallback
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.font_ops import (
        DEFAULT_BASE_FONT,
        FRENCH_LETTERS,
        FRENCH_LOWER_ACCENTED,
        FRENCH_LOWER_ASCII,
        add_noliaison_spaces,
        add_silent_and_keep_glyphs,
        get_french_glyph_map,
    )

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "curated"

FRENCH_LOWER = FRENCH_LOWER_ASCII + FRENCH_LOWER_ACCENTED
VOWEL_LOWER = "aàâäæeéèêëiîïoôöœuùûüy"
CONS_NO_H_LOWER = "bcdfgjklmnpqrstvwxzç"

# Ambiguous keys in pronounced_finals.json that must NOT be unconditionally protected.
SKIP_AMBIGUOUS_PROTECT = frozenset({"chat", "est", "tout"})

# Singular pronounced-t words that do not take a French plural -s form to protect.
NO_PLURAL_T = frozenset({"cet", "chut", "est", "huit", "ouest", "sept", "tout", "zut"})

# Additional high-frequency pronounced -ers forms (beyond plurals of pronounced_finals["er"]).
EXTRA_PRONOUNCED_ERS = (
    "blazers",
    "cathéters",
    "challengers",
    "dessers",
    "divers",
    "envers",
    "esters",
    "hamburgers",
    "impers",
    "khmers",
    "pers",
    "pervers",
    "ressers",
    "revers",
    "rollers",
    "sers",
    "sweaters",
    "tiers",
    "travers",
    "univers",
    "vers",
    "waters",
)

# Extra plural forms of h_aspire exact_words missing from h_aspire.json.
EXTRA_H_ASPIRE_EXACT = ("hiboux",)

# Clean ASCII-safe class base names for every lowercase French letter.
LETTER_CLASS_KEY: dict[str, str] = {
    ch: ch for ch in FRENCH_LOWER_ASCII
} | {
    "à": "agrave",
    "â": "acirc",
    "ä": "adier",
    "æ": "ae",
    "ç": "cced",
    "é": "eacute",
    "è": "egrave",
    "ê": "ecirc",
    "ë": "edier",
    "î": "icirc",
    "ï": "idier",
    "ô": "ocirc",
    "ö": "odier",
    "œ": "oe",
    "ù": "ugrave",
    "û": "ucirc",
    "ü": "udier",
    "ÿ": "ydier",
}


def _cls(name: str, glyphs: Sequence[str]) -> str:
    return f"@{name} = [{' '.join(glyphs)}];"


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _merge_action(
    bucket: dict[str, dict[int, str]],
    word: str,
    indices: Sequence[int],
    lookup: str = "to_keep",
) -> None:
    w = word.lower()
    entry = bucket.setdefault(w, {})
    for idx in indices:
        if idx < 0 or idx >= len(w):
            raise ValueError(f"Index {idx} out of range for word {word!r}")
        entry[idx] = lookup


class FeaBuilder:
    """Structured OpenType FEA generator for Muet Sans."""

    def __init__(
        self,
        char_to_glyph: Mapping[str, str],
        base_to_silent: Mapping[str, str],
        base_to_keep: Mapping[str, str],
        space_to_noliaison: Mapping[str, str],
        apos_glyphs: Sequence[str],
        hyphen_glyphs: Sequence[str],
        data_dir: Path,
    ) -> None:
        self.char_to_glyph = dict(char_to_glyph)
        self.base_to_silent = dict(base_to_silent)
        self.base_to_keep = dict(base_to_keep)
        self.space_to_noliaison = dict(space_to_noliaison)
        self.space_glyphs = list(space_to_noliaison.keys())
        self.noliaison_glyphs = list(space_to_noliaison.values())
        self.apos_glyphs = list(apos_glyphs)
        self.hyphen_glyphs = list(hyphen_glyphs)
        self.data_dir = data_dir

        self.stage_lookups: list[str] = []
        self.helper_lookups: list[str] = []
        self.stats: dict[str, Any] = defaultdict(int)

        self.used_base_cls: set[str] = set()
        self.used_keep_cls: set[str] = set()
        self.used_silent_cls: set[str] = set()
        self.used_any_cls: set[str] = set()

        self.lines: list[str] = []

    def _pair(self, ch: str) -> list[str]:
        lo = self.char_to_glyph[ch.lower()]
        hi = self.char_to_glyph[ch.upper()]
        return [lo, hi] if lo != hi else [lo]

    def _pair_k(self, ch: str) -> list[str]:
        return [self.base_to_keep[g] for g in self._pair(ch)]

    def _pair_s(self, ch: str) -> list[str]:
        return [self.base_to_silent[g] for g in self._pair(ch)]

    def _tok(self, ch: str, mode: str = "base") -> str:
        """Return FEA class token for a character or punctuation mark."""
        if ch in ("'", "\u2019"):
            return "@APOS"
        if ch == "-":
            return "@HYPHEN"
        lo = ch.lower()
        key = LETTER_CLASS_KEY.get(lo)
        if key is None:
            raise ValueError(f"Unsupported character in curated rule: {ch!r}")
        if mode == "base":
            self.used_base_cls.add(lo)
            return f"@L_{key}"
        if mode == "keep":
            self.used_keep_cls.add(lo)
            return f"@K_{key}"
        if mode == "silent":
            self.used_silent_cls.add(lo)
            return f"@S_{key}"
        if mode == "any":
            self.used_any_cls.add(lo)
            return f"@A_{key}"
        raise ValueError(f"Unknown token mode: {mode!r}")

    def _word_tokens(
        self,
        word: str,
        *,
        default_mode: str = "base",
        target_lookups: Mapping[int, str] | None = None,
        mode_overrides: Mapping[int, str] | None = None,
        anchor_start: bool = False,
    ) -> str:
        """Format a word rule sequence with exact lookup markers.

        When ``anchor_start`` is True, index 0 is guaranteed to be marked
        (using ``ident_letter`` if not already targeted) so ``ignore sub``
        templates anchored at Input[0] align with the first letter.
        """
        targets = dict(target_lookups) if target_lookups else {}
        if anchor_start and 0 not in targets:
            targets[0] = "ident_letter"
        first_idx = min(targets) if targets else None
        last_idx = max(targets) if targets else None
        parts: list[str] = []
        for idx, ch in enumerate(word):
            mode = (
                mode_overrides[idx]
                if mode_overrides and idx in mode_overrides
                else default_mode
            )
            tok = self._tok(ch, mode=mode)
            if idx in targets:
                parts.append(f"{tok}' lookup {targets[idx]}")
            elif first_idx is not None and last_idx is not None and first_idx < idx < last_idx:
                parts.append(f"{tok}'")
            else:
                parts.append(tok)
        return " ".join(parts)

    def _add_lookup(self, name: str, body: Sequence[str], *, helper: bool = False) -> None:
        self.lines.append(f"lookup {name} {{")
        self.lines.extend(f"    {line}" for line in body)
        self.lines.append(f"}} {name};")
        self.lines.append("")
        if helper:
            self.helper_lookups.append(name)
        else:
            self.stage_lookups.append(name)

    def _emit_grouped_word_rules(
        self,
        prefix: str,
        word_actions: Mapping[str, Mapping[int, str]],
        *,
        default_mode: str = "base",
        boundary_start: bool = True,
        boundary_end: bool = True,
        ignore_class: str = "@WORD",
        lookahead_suffix: str = "",
        mode_overrides_fn: Any = None,
        stat_key: str = "word_rules",
    ) -> None:
        """Emit compact length-grouped lookups sharing just two ``ignore sub`` rules."""
        by_len: dict[int, list[tuple[str, Mapping[int, str]]]] = defaultdict(list)
        for word, actions in sorted(word_actions.items()):
            if not actions:
                continue
            by_len[len(word)].append((word, actions))

        for length in sorted(by_len):
            entries = by_len[length]
            body: list[str] = []
            if boundary_start:
                tail = " ".join([ignore_class] * (length - 1))
                after = f"{ignore_class}' {tail}" if tail else f"{ignore_class}'"
                body.append(f"ignore sub @WORD {after};")
            if boundary_end:
                tail = " ".join([ignore_class] * (length - 1))
                seq = f"{ignore_class}' {tail}" if tail else f"{ignore_class}'"
                body.append(f"ignore sub {seq} @WORD;")
            for word, actions in entries:
                overrides = mode_overrides_fn(word, actions) if mode_overrides_fn else None
                rule = self._word_tokens(
                    word,
                    default_mode=default_mode,
                    target_lookups=actions,
                    mode_overrides=overrides,
                    anchor_start=boundary_start,
                )
                suffix = f" {lookahead_suffix}" if lookahead_suffix else ""
                body.append(f"sub {rule}{suffix};")
                self.stats[stat_key] += 1
            self._add_lookup(f"{prefix}_len{length}", body)

    def _emit_helper_lookups(self) -> None:
        self._add_lookup(
            "ident_letter",
            ["sub @LETTER by @LETTER;"],
            helper=True,
        )
        keep_lines = [
            f"sub {base} by {keep};" for base, keep in self.base_to_keep.items()
        ]
        self._add_lookup("to_keep", keep_lines, helper=True)

        # to_silent maps all base letters plus .keep letters that later stages may fade
        # (ent homographs e/n and contextual six/dix x).
        silent_lines = [
            f"sub {base} by {silent};" for base, silent in self.base_to_silent.items()
        ]
        for ch in ("e", "n", "x"):
            for base_g in self._pair(ch):
                silent_lines.append(
                    f"sub {self.base_to_keep[base_g]} by {self.base_to_silent[base_g]};"
                )
        self._add_lookup("to_silent", silent_lines, helper=True)

        restore_lines = [
            f"sub {silent} by {base};" for base, silent in self.base_to_silent.items()
        ]
        self._add_lookup("to_base_from_silent", restore_lines, helper=True)

        nl_lines = [
            f"sub {base} by {nl};" for base, nl in self.space_to_noliaison.items()
        ]
        self._add_lookup("to_noliaison", nl_lines, helper=True)

    def _emit_stage0_unsafe(self) -> None:
        self._add_lookup(
            "mark_ident_unsafe_fwd",
            ["sub @LETTER' lookup ident_letter @LETTER;"],
        )
        self._add_lookup(
            "mark_ident_unsafe_bwd",
            ["sub @LETTER @LETTER' lookup ident_letter;"],
        )
        self._add_lookup(
            "mark_ident_unsafe_space",
            ["sub @LETTER' lookup ident_letter @SPACE @LETTER;"],
        )

    def _emit_stage1_protect(
        self,
        pronounced_finals: dict[str, Any],
        ent_verbs: dict[str, Any],
    ) -> None:
        # 1a. Inverted -t- (e.g. parle-t-il, a-t-elle).
        self._add_lookup(
            "protect_inverted_t",
            [f"sub @HYPHEN {self._tok('t')}' lookup to_keep @HYPHEN;"],
        )

        # 1b. Compound / contextual protections containing apostrophes or hyphens.
        # Kept in isolated lookups so ignore clauses never leak across unrelated words.
        self._add_lookup(
            "protect_l_est",
            [
                f"ignore sub @WORD {self._tok('l')}' @APOS {self._tok('e')} {self._tok('s')} {self._tok('t')};",
                f"ignore sub {self._tok('l')}' @APOS {self._tok('e')} {self._tok('s')} {self._tok('t')} @WORD;",
                "sub " + self._word_tokens("l'est", target_lookups={3: "to_keep", 4: "to_keep"}, anchor_start=True) + ";",
            ],
        )
        self._add_lookup(
            "protect_d_est",
            [
                f"ignore sub @WORD {self._tok('d')}' @APOS {self._tok('e')} {self._tok('s')} {self._tok('t')};",
                f"ignore sub {self._tok('d')}' @APOS {self._tok('e')} {self._tok('s')} {self._tok('t')} @WORD;",
                "sub " + self._word_tokens("d'est", target_lookups={3: "to_keep", 4: "to_keep"}, anchor_start=True) + ";",
            ],
        )
        # nord-est / sud-est keep s and t; nord-est also keeps d of nord (/nɔʁdɛst/).
        for compass in ("nord-est", "sud-est"):
            targets = {len(compass) - 2: "to_keep", len(compass) - 1: "to_keep"}
            if compass == "nord-est":
                targets[3] = "to_keep"
            tokens_mark = self._word_tokens(
                compass,
                target_lookups=targets,
                anchor_start=True,
            )
            p0 = self._tok(compass[0])
            rest = " ".join(self._tok(c) for c in compass[1:])
            self._add_lookup(
                f"protect_{compass.replace('-', '_')}",
                [
                    f"ignore sub @WORD {p0}' {rest};",
                    f"ignore sub {p0}' {rest} @WORD;",
                    f"sub {tokens_mark};",
                ],
            )

        # l'as / l’as keeps final s ("l'as de pique") while "tu as" fades s.
        self._add_lookup(
            "protect_l_as",
            [
                f"ignore sub @WORD {self._tok('l')}' @APOS {self._tok('a')} {self._tok('s')};",
                f"ignore sub {self._tok('l')}' @APOS {self._tok('a')} {self._tok('s')} @WORD;",
                "sub " + self._word_tokens("l'as", target_lookups={3: "to_keep"}, anchor_start=True) + ";",
            ],
        )

        # vingt- keeps final t (g still fades in Stage 2).
        self._add_lookup(
            "protect_vingt_hyphen",
            [
                f"sub {self._tok('v')} {self._tok('i')} {self._tok('n')} {self._tok('g')} {self._tok('t')}' lookup to_keep @HYPHEN;"
            ],
        )

        # peut-être keeps t pronounced in liaison before être.
        peut_etre_rest = " ".join(self._tok(c) for c in "eut-être")
        self._add_lookup(
            "protect_peut_etre",
            [
                f"ignore sub @WORD {self._tok('p')}' {peut_etre_rest};",
                f"ignore sub {self._tok('p')}' {peut_etre_rest} @WORD;",
                f"sub {self._word_tokens('peut-être', target_lookups={3: 'to_keep'}, anchor_start=True)};",
            ],
        )

        # aujourd'hui keeps d pronounced before apostrophe.
        auj_rest = " ".join(self._tok(c) for c in "ujourd'hui")
        self._add_lookup(
            "protect_aujourd_hui",
            [
                f"ignore sub @WORD {self._tok('a')}' {auj_rest};",
                "sub " + self._word_tokens("aujourd'hui", target_lookups={6: "to_keep"}, anchor_start=True) + ";",
            ],
        )

        # week-end / week-ends keep d pronounced.
        for we in ("week-end", "week-ends"):
            d_idx = we.index("d")
            we_rest = " ".join(self._tok(c) for c in we[1:])
            self._add_lookup(
                f"protect_{we.replace('-', '_')}",
                [
                    f"ignore sub @WORD {self._tok('w')}' {we_rest};",
                    f"ignore sub {self._tok('w')}' {we_rest} @WORD;",
                    f"sub {self._word_tokens(we, target_lookups={d_idx: 'to_keep'}, anchor_start=True)};",
                ],
            )

        # 1c. Merge all pure-letter Stage 1 protections so overlapping words
        # (e.g. chips protecting both p and s) emit one single rule.
        word_protects: dict[str, dict[int, str]] = {}

        # Contextual six/dix: protect x here; Stage 4b fades x before consonant / noliaison.
        for w in ("six", "dix"):
            _merge_action(word_protects, w, [len(w) - 1])

        # Pronounced final categories (s, t, d, x, z, p, g, er, e, es).
        words_by_cat = pronounced_finals["words"]
        for cat in ("s", "t", "d", "x", "z", "p", "g"):
            for w in words_by_cat[cat]:
                if "-" in w or "'" in w:
                    continue
                _merge_action(word_protects, w, [len(w) - 1])

        # Pronounced -er (keep r) + singular/plural coverage.
        # In both `w` (e.g. mer) and `f"{w}s"` (e.g. mers), r sits at len(w) - 1.
        for w in words_by_cat["er"]:
            if "-" in w or "'" in w:
                continue
            r_idx = len(w) - 1
            _merge_action(word_protects, w, [r_idx])
            if not w.endswith("s"):
                _merge_action(word_protects, f"{w}s", [r_idx])

        # Extra pronounced -ers words (vers, envers, travers, tiers, etc.).
        for w in EXTRA_PRONOUNCED_ERS:
            _merge_action(word_protects, w, [len(w) - 2])

        # Monosyllabic e clitics and monosyllabic -es (keep e; s still fades in Stage 3).
        for w in words_by_cat["e"]:
            _merge_action(word_protects, w, [len(w) - 1])
        for w in words_by_cat["es"]:
            _merge_action(word_protects, w, [len(w) - 2])

        # Plural consonant protections for pronounced-consonant nouns (buts, tests,
        # stands, caps, blogs, etc.) so Stage 3 pre-s cluster fading skips them.
        for cat in ("t", "d", "p", "g"):
            for w in words_by_cat[cat]:
                if "-" in w or "'" in w or w.endswith("s"):
                    continue
                if cat == "t" and w in NO_PLURAL_T:
                    continue
                _merge_action(word_protects, f"{w}s", [len(w) - 1])

        # -nc exceptions (donc, zinc).
        for w in pronounced_finals["nc_exceptions"]:
            _merge_action(word_protects, w, [len(w) - 1])

        # Remaining cautious ambiguous entries (skipping chat, est, tout).
        for w in pronounced_finals.get("ambiguous_protected", {}):
            if w in SKIP_AMBIGUOUS_PROTECT or "-" in w or "'" in w:
                continue
            _merge_action(word_protects, w, [len(w) - 1])

        # ent_verbs exceptions + homographs: protect e and n (ils/elles overrides in Stage 2).
        for w in ent_verbs["suffix_exceptions"]:
            if "-" in w or "'" in w:
                continue
            _merge_action(word_protects, w, [len(w) - 3, len(w) - 2])
        for w in ent_verbs["homographs"]:
            if "-" in w or "'" in w:
                continue
            _merge_action(word_protects, w, [len(w) - 3, len(w) - 2])

        self._emit_grouped_word_rules(
            "protect_words",
            word_protects,
            default_mode="base",
            boundary_start=True,
            boundary_end=True,
            ignore_class="@LETTER",
            stat_key="stage1_word_rules",
        )

        # 1d. Safe pronounced final suffixes (-ex, -ox, -ax, -yx, -ynx, -ing, -ings).
        safe_suffixes = pronounced_finals["safe_suffixes"]
        x_suffix_body = [f"ignore sub {self._tok('x')}' @WORD;"]
        for suf in ("-ex", "-ox", "-ax", "-yx", "-ynx"):
            if suf not in safe_suffixes:
                continue
            body_chars = suf[1:]
            prefix_toks = " ".join(self._tok(c) for c in body_chars[:-1])
            x_suffix_body.append(
                f"sub {prefix_toks} {self._tok('x')}' lookup to_keep;"
            )
        self._add_lookup("protect_suffix_x", x_suffix_body)

        ing_exceptions = [
            w for w in safe_suffixes["-ing"]["exceptions"] if "-" not in w and "'" not in w
        ]
        ing_body = [f"ignore sub {self._tok('g')}' @WORD;"]
        for exc in sorted(ing_exceptions):
            prefix = " ".join(self._tok(c) for c in exc[:-1])
            ing_body.append(f"ignore sub {prefix} {self._tok('g')}';")
        ing_body.append(
            f"sub {self._tok('i')} {self._tok('n')} {self._tok('g')}' lookup to_keep;"
        )
        self._add_lookup("protect_suffix_ing", ing_body)

        ings_body = [f"ignore sub {self._tok('g')}' {self._tok('s')} @WORD;"]
        for exc in sorted(ing_exceptions):
            prefix = " ".join(self._tok(c) for c in exc[:-1])
            ings_body.append(f"ignore sub {prefix} {self._tok('g')}' {self._tok('s')};")
        ings_body.append(
            f"sub {self._tok('i')} {self._tok('n')} {self._tok('g')}' lookup to_keep {self._tok('s')};"
        )
        self._add_lookup("protect_suffix_ings", ings_body)

    def _emit_stage2_force_silent(
        self,
        force_silent: dict[str, Any],
        ent_verbs: dict[str, Any],
    ) -> None:
        # 2a. Exact word overrides from force_silent.json.
        # Use @ANY for non-target letters so Stage 1 .keep (e.g. fils s.keep,
        # sept t.keep, août t.keep) still matches, while target letters stay
        # base so Stage 1 compass l'est/d'est/nord-est/sud-est stays untouched.
        fs_words: dict[str, dict[int, str]] = {}
        for word, meta in force_silent["words"].items():
            if "-" in word or "'" in word:
                continue
            _merge_action(fs_words, word, meta["silent_indices"], lookup="to_silent")

        def _fs_mode_overrides(word: str, actions: Mapping[int, str]) -> dict[int, str]:
            return {
                idx: ("base" if idx in actions else "any")
                for idx in range(len(word))
            }

        self._emit_grouped_word_rules(
            "force_silent_words",
            fs_words,
            default_mode="any",
            boundary_start=True,
            boundary_end=True,
            ignore_class="@WORD",
            mode_overrides_fn=_fs_mode_overrides,
            stat_key="stage2_word_rules",
        )

        # 2b. Stem overrides from force_silent.json.
        # Enforce word-start on prompt/exempt to avoid impromptu/téléprompteur.
        anchored_stems = {"prompt", "exempt"}
        for stem_entry in force_silent["stems"]:
            stem = stem_entry["stem"].lower()
            offsets = stem_entry["silent_offsets"]
            targets = {off: "to_silent" for off in offsets}
            overrides = {
                idx: ("base" if idx in targets else "any")
                for idx in range(len(stem))
            }
            body: list[str] = []
            if stem in anchored_stems:
                tail = " ".join(["@WORD"] * (len(stem) - 1))
                body.append(f"ignore sub @WORD @WORD' {tail};")
                rule = self._word_tokens(
                    stem,
                    default_mode="any",
                    target_lookups=targets,
                    mode_overrides=overrides,
                    anchor_start=True,
                )
            else:
                rule = self._word_tokens(
                    stem,
                    default_mode="any",
                    target_lookups=targets,
                    mode_overrides=overrides,
                    anchor_start=False,
                )
            body.append(f"sub {rule};")
            safe_name = stem.replace("-", "_hyphen")
            self._add_lookup(f"force_stem_{safe_name}", body)
            self.stats["stage2_stem_rules"] += 1

        # 2c. Contextual ils/elles + homograph -ent verbs (override Stage 1 e.keep/n.keep).
        homographs = sorted(w.lower() for w in ent_verbs["homographs"])
        for pronoun in ("ils", "elles"):
            by_len: dict[int, list[str]] = defaultdict(list)
            for w in homographs:
                by_len[len(w)].append(w)
            for k in sorted(by_len):
                total_len = len(pronoun) + 1 + k  # pronoun + @SPACE + homograph
                p_tail = " ".join(["@WORD"] * (len(pronoun) - 1))
                w_tail = " ".join(["@WORD"] * k)
                body = [
                    f"ignore sub @WORD @WORD' {p_tail} @SPACE {w_tail};",
                    f"ignore sub @WORD' {p_tail} @SPACE {w_tail} @WORD;",
                ]
                for w in by_len[k]:
                    p_toks = " ".join(f"{self._tok(c, mode='any')}'" for c in pronoun)
                    p_toks = f"{self._tok(pronoun[0], mode='any')}' lookup ident_letter " + " ".join(
                        f"{self._tok(c, mode='any')}'" for c in pronoun[1:]
                    )
                    w_toks_parts: list[str] = []
                    for idx, c in enumerate(w):
                        if idx in (k - 3, k - 2):
                            w_toks_parts.append(f"{self._tok(c, mode='keep')}' lookup to_silent")
                        elif idx == k - 1:
                            w_toks_parts.append(f"{self._tok(c, mode='base')}' lookup to_silent")
                        else:
                            w_toks_parts.append(f"{self._tok(c, mode='any')}'")
                    body.append(f"sub {p_toks} @SPACE' {' '.join(w_toks_parts)};")
                    self.stats["stage2_homograph_rules"] += 1
                self._add_lookup(f"force_{pronoun}_homog_len{k}", body)
                _ = total_len

        # 2d. Verified 3pl -ent suffixes (all 33 verified suffixes; suffix_exceptions
        # and non-ils/elles homographs already have e.keep/n.keep so base @E @N skips them).
        ent_suffixes = sorted(
            ent_verbs.get("all_verified_suffixes", ent_verbs["safe_suffixes"]),
            key=lambda s: (-len(s), s),
        )
        ent_suf_body = [
            f"ignore sub {self._tok('e')}' {self._tok('n')} {self._tok('t')} @WORD;"
        ]
        for suf in ent_suffixes:
            prefix = " ".join(self._tok(c, mode="any") for c in suf[:-3])
            ent_suf_body.append(
                f"sub {prefix} {self._tok('e')}' lookup to_silent {self._tok('n')}' lookup to_silent {self._tok('t')}' lookup to_silent;"
            )
            self.stats["stage2_ent_suffix_rules"] += 1
        self._add_lookup("force_ent_suffixes", ent_suf_body)

        # 2e. Explicit high-frequency -ent verbs not covered by the suffix list.
        explicit_verbs: dict[str, dict[int, str]] = {}
        for w in ent_verbs["explicit_verbs"]:
            if "-" in w or "'" in w:
                continue
            _merge_action(
                explicit_verbs,
                w,
                [len(w) - 3, len(w) - 2, len(w) - 1],
                lookup="to_silent",
            )

        self._emit_grouped_word_rules(
            "force_ent_explicit",
            explicit_verbs,
            default_mode="any",
            boundary_start=True,
            boundary_end=True,
            ignore_class="@WORD",
            mode_overrides_fn=_fs_mode_overrides,
            stat_key="stage2_ent_explicit_rules",
        )

    def _emit_stage3_general_silent(self) -> None:
        # Run digraph protection right before fading remaining h so Stages 1 & 2
        # see pure base h everywhere (including ch/ph/sh words and -chent/-phent/-shent).
        # Exclude désh* and transh* where s + h is a morpheme boundary, not the sh digraph.
        self._add_lookup(
            "protect_digraph_h",
            [
                f"ignore sub {self._tok('d')} {self._tok('é')} {self._tok('s')} {self._tok('h')}';",
                f"ignore sub {self._tok('t')} {self._tok('r')} {self._tok('a')} {self._tok('n')} {self._tok('s')} {self._tok('h')}';",
                f"sub [{self._tok('c')} {self._tok('p')} {self._tok('s')}] {self._tok('h')}' lookup to_keep;",
            ],
        )

        self._add_lookup(
            "general_silent_h",
            [f"sub {self._tok('h')}' lookup to_silent;"],
        )

        finals_cls = " ".join(self._tok(c) for c in "stdxzpg")
        self._add_lookup(
            "general_silent_finals",
            [
                f"ignore sub [{finals_cls}]' @WORD;",
                f"sub @WORD [{finals_cls}]' lookup to_silent;",
            ],
        )

        self._add_lookup(
            "general_silent_nc",
            [
                f"ignore sub {self._tok('c')}' @WORD;",
                f"sub {self._tok('n', mode='any')} {self._tok('c')}' lookup to_silent;",
            ],
        )

        pre_s_cls = " ".join(self._tok(c) for c in "tdpg")
        s_sil = self._tok("s", mode="silent")
        self._add_lookup(
            "general_silent_pre_s_tdpg",
            [
                f"ignore sub [{pre_s_cls}]' {s_sil} @WORD;",
                f"sub [{pre_s_cls}]' lookup to_silent {s_sil};",
            ],
        )

        self._add_lookup(
            "general_silent_ncs",
            [
                f"ignore sub {self._tok('c')}' {s_sil} @WORD;",
                f"sub {self._tok('n', mode='any')} {self._tok('c')}' lookup to_silent {s_sil};",
            ],
        )

        self._add_lookup(
            "general_silent_er",
            [
                f"ignore sub {self._tok('r')}' @WORD;",
                f"sub @WORD {self._tok('e', mode='any')} {self._tok('r')}' lookup to_silent;",
            ],
        )

        self._add_lookup(
            "general_silent_ers",
            [
                f"ignore sub {self._tok('r')}' {s_sil} @WORD;",
                f"sub @WORD {self._tok('e', mode='any')} {self._tok('r')}' lookup to_silent {s_sil};",
            ],
        )

        self._add_lookup(
            "general_silent_e",
            [
                f"ignore sub {self._tok('e')}' @WORD;",
                f"sub @WORD {self._tok('e')}' lookup to_silent;",
            ],
        )

        self._add_lookup(
            "general_silent_es",
            [
                f"ignore sub {self._tok('e')}' {s_sil} @WORD;",
                f"sub @WORD {self._tok('e')}' lookup to_silent {s_sil};",
            ],
        )

        # Fade final e in est-ce (/ɛs/) while keeping standalone ce (/sə/) protected.
        self._add_lookup(
            "general_silent_est_ce",
            [
                f"ignore sub @WORD {self._tok('e', mode='any')}' {self._tok('s', mode='silent')} {self._tok('t', mode='silent')} @HYPHEN {self._tok('c', mode='any')} {self._tok('e', mode='any')};",
                f"ignore sub {self._tok('e', mode='any')}' {self._tok('s', mode='silent')} {self._tok('t', mode='silent')} @HYPHEN {self._tok('c', mode='any')} {self._tok('e', mode='any')} @WORD;",
                f"sub {self._tok('e', mode='any')}' lookup ident_letter {self._tok('s', mode='silent')}' {self._tok('t', mode='silent')}' @HYPHEN' {self._tok('c', mode='any')}' {self._tok('e', mode='keep')}' lookup to_silent;",
            ],
        )

    def _emit_stage4_liaisons(
        self,
        h_aspire: dict[str, Any],
        liaisons: dict[str, Any],
    ) -> None:
        # 4a. Mark spaces before h aspiré prefixes -> .noliaison.
        pref_body: list[str] = []
        for pref in sorted(h_aspire["safe_prefixes"]):
            toks = " ".join(
                self._tok(c, mode="silent" if i == 0 and c.lower() == "h" else "any")
                for i, c in enumerate(pref)
            )
            pref_body.append(f"sub @SPACE' lookup to_noliaison {toks};")
            self.stats["stage4_h_aspire_prefixes"] += 1
        self._add_lookup("mark_noliaison_h_aspire_prefixes", pref_body)

        # Never liaise across a space into the conjunction "et".
        self._add_lookup(
            "mark_noliaison_et",
            [
                f"ignore sub @SPACE' {self._tok('e', mode='any')} {self._tok('t', mode='silent')} @WORD;",
                f"sub @SPACE' lookup to_noliaison {self._tok('e', mode='any')} {self._tok('t', mode='silent')};",
            ],
        )

        # Exact h aspiré words + non-liaison vowel words (grouped by length).
        exact_words = sorted(
            set(h_aspire["exact_words"])
            | set(EXTRA_H_ASPIRE_EXACT)
            | set(h_aspire["non_liaison_vowel_words"])
        )
        pure_exact: dict[int, list[str]] = defaultdict(list)
        compound_exact: list[str] = []
        for w in exact_words:
            if "-" in w or "'" in w:
                compound_exact.append(w)
            else:
                pure_exact[len(w)].append(w)

        for k in sorted(pure_exact):
            tail = " ".join(["@WORD"] * k)
            body = [f"ignore sub @SPACE' {tail} @WORD;"]
            for w in pure_exact[k]:
                toks = " ".join(
                    self._tok(c, mode="silent" if i == 0 and c.lower() == "h" else "any")
                    for i, c in enumerate(w)
                )
                body.append(f"sub @SPACE' lookup to_noliaison {toks};")
                self.stats["stage4_noliaison_exact"] += 1
            self._add_lookup(f"mark_noliaison_exact_len{k}", body)

        for w in compound_exact:
            toks = " ".join(
                self._tok(c, mode="silent" if i == 0 and c.lower() == "h" else "any")
                for i, c in enumerate(w)
            )
            safe_name = w.replace("-", "_").replace("'", "_").replace("œ", "oe")
            self._add_lookup(
                f"mark_noliaison_cmp_{safe_name}",
                [
                    f"ignore sub @SPACE' {toks} @WORD;",
                    f"sub @SPACE' lookup to_noliaison {toks};",
                ],
            )
            self.stats["stage4_noliaison_exact"] += 1

        # 4b. Contextual six/dix: x.keep -> x.silent before consonant or .noliaison space.
        self._add_lookup(
            "six_dix_before_consonant",
            [
                "ignore sub @WORD @WORD' @WORD @WORD;",
                f"sub {self._tok('s', mode='any')}' lookup ident_letter {self._tok('i', mode='any')}' {self._tok('x', mode='keep')}' lookup to_silent @SPACE @CONS_START;",
                f"sub {self._tok('s', mode='any')}' lookup ident_letter {self._tok('i', mode='any')}' {self._tok('x', mode='keep')}' lookup to_silent @SPACE_NOLIAISON;",
                f"sub {self._tok('d', mode='any')}' lookup ident_letter {self._tok('i', mode='any')}' {self._tok('x', mode='keep')}' lookup to_silent @SPACE @CONS_START;",
                f"sub {self._tok('d', mode='any')}' lookup ident_letter {self._tok('i', mode='any')}' {self._tok('x', mode='keep')}' lookup to_silent @SPACE_NOLIAISON;",
            ],
        )

        # Hyphenated subject-verb / clitic inversion liaison (e.g. dit-elle, est-il,
        # sont-ils, peut-on, prend-il, vient-elle, vas-y, prends-en).
        inv_cls = f"[{self._tok('t', mode='silent')} {self._tok('d', mode='silent')} {self._tok('s', mode='silent')}]"
        inv_by_len: dict[int, list[str]] = defaultdict(list)
        for pron in ("il", "ils", "elle", "elles", "on", "en", "y"):
            inv_by_len[len(pron)].append(pron)
        for k in sorted(inv_by_len):
            tail = " ".join(["@WORD"] * k)
            body = [f"ignore sub {inv_cls}' @HYPHEN {tail} @WORD;"]
            for pron in inv_by_len[k]:
                p_toks = " ".join(self._tok(c, mode="any") for c in pron)
                body.append(f"sub {inv_cls}' lookup to_base_from_silent @HYPHEN {p_toks};")
                self.stats["stage4_inversion_liaisons"] += 1
            self._add_lookup(f"liaison_inversion_len{k}", body)

        # 4c. Regular liaison trigger words (restore final .silent -> base before
        # @SPACE [@VOWEL_START @H_SILENT]; .noliaison spaces block liaison automatically).
        liaison_actions: dict[str, dict[int, str]] = {}
        skip_triggers = {"six", "dix", "quand"}
        for cons, words in liaisons["triggers"].items():
            for raw_w in words:
                w = raw_w.lower()
                if w in skip_triggers:
                    continue
                if "'" in w:
                    # c'est, n'est, qu'est are already covered by 'est' since @APOS is not in @WORD.
                    continue
                if "-" in w:
                    continue
                if not w.endswith(cons):
                    raise ValueError(f"Liaison word {w!r} does not end in {cons!r}")
                _merge_action(liaison_actions, w, [len(w) - 1], lookup="to_base_from_silent")

        def _liaison_overrides(word: str, actions: Mapping[int, str]) -> dict[int, str]:
            return {
                idx: ("silent" if idx in actions else "any")
                for idx in range(len(word))
            }

        self._emit_grouped_word_rules(
            "liaison_unfade",
            liaison_actions,
            default_mode="any",
            boundary_start=True,
            boundary_end=False,
            ignore_class="@WORD",
            lookahead_suffix="@SPACE [@VOWEL_START @H_SILENT]",
            mode_overrides_fn=_liaison_overrides,
            stat_key="stage4_liaison_triggers",
        )

        # 4d. Contextual quand liaison (restricted to liaison_before list in liaisons.json).
        quand_targets = liaisons["contextual_words"]["quand"]["liaison_before"]
        q_by_len: dict[int, list[str]] = defaultdict(list)
        for tw in quand_targets:
            q_by_len[len(tw)].append(tw.lower())

        for tlen in sorted(q_by_len):
            q_tail = " ".join(["@WORD"] * 4)
            t_tail = " ".join(["@WORD"] * tlen)
            body = [
                f"ignore sub @WORD @WORD' {q_tail} @SPACE {t_tail};",
                f"ignore sub @WORD' {q_tail} @SPACE {t_tail} @WORD;",
            ]
            for tw in sorted(q_by_len[tlen]):
                q_toks = self._word_tokens(
                    "quand",
                    default_mode="any",
                    target_lookups={4: "to_base_from_silent"},
                    mode_overrides={4: "silent"},
                    anchor_start=True,
                )
                tw_toks = " ".join(self._tok(c, mode="any") for c in tw)
                body.append(f"sub {q_toks} @SPACE {tw_toks};")
                self.stats["stage4_quand_targets"] += 1
            self._add_lookup(f"liaison_quand_len{tlen}", body)

    def _emit_stage5_normalize(self) -> None:
        lines = [
            f"sub {keep} by {base};" for base, keep in self.base_to_keep.items()
        ] + [
            f"sub {nl} by {base};" for base, nl in self.space_to_noliaison.items()
        ]
        self._add_lookup("normalize_transient", lines)

    def build(self) -> tuple[str, dict[str, Any]]:
        h_aspire = _load_json(self.data_dir / "h_aspire.json")
        liaisons = _load_json(self.data_dir / "liaisons.json")
        ent_verbs = _load_json(self.data_dir / "ent_verbs.json")
        pronounced_finals = _load_json(self.data_dir / "pronounced_finals.json")
        force_silent = _load_json(self.data_dir / "force_silent.json")

        self._emit_helper_lookups()
        self._emit_stage0_unsafe()
        self._emit_stage1_protect(pronounced_finals, ent_verbs)
        self._emit_stage2_force_silent(force_silent, ent_verbs)
        self._emit_stage3_general_silent()
        self._emit_stage4_liaisons(h_aspire, liaisons)
        self._emit_stage5_normalize()

        # Always define classes referenced directly in global rules.
        self.used_silent_cls.add("h")
        self.used_silent_cls.add("s")

        all_base = list(self.base_to_silent.keys())
        all_silent = list(self.base_to_silent.values())
        all_keep = list(self.base_to_keep.values())
        all_word = all_base + all_silent + all_keep

        vowel_start: list[str] = []
        for ch in VOWEL_LOWER:
            vowel_start.extend(self._pair(ch))
            vowel_start.extend(self._pair_k(ch))
            vowel_start.extend(self._pair_s(ch))

        cons_start: list[str] = []
        for ch in CONS_NO_H_LOWER:
            cons_start.extend(self._pair(ch))
            cons_start.extend(self._pair_k(ch))
            cons_start.extend(self._pair_s(ch))

        header: list[str] = [
            "languagesystem DFLT dflt;",
            "languagesystem latn dflt;",
            "",
            _cls("LETTER", all_base),
            _cls("SILENT", all_silent),
            _cls("KEEP", all_keep),
            _cls("WORD", all_word),
            _cls("SPACE", self.space_glyphs),
            _cls("SPACE_NOLIAISON", self.noliaison_glyphs),
            _cls("APOS", self.apos_glyphs),
            _cls("HYPHEN", self.hyphen_glyphs),
            _cls("VOWEL_START", vowel_start),
            _cls("H_SILENT", self._pair_s("h")),
            _cls("CONS_START", cons_start),
            "",
        ]

        for ch in FRENCH_LOWER:
            key = LETTER_CLASS_KEY[ch]
            if ch in self.used_base_cls:
                header.append(_cls(f"L_{key}", self._pair(ch)))
            if ch in self.used_keep_cls:
                header.append(_cls(f"K_{key}", self._pair_k(ch)))
            if ch in self.used_silent_cls:
                header.append(_cls(f"S_{key}", self._pair_s(ch)))
            if ch in self.used_any_cls:
                header.append(
                    _cls(f"A_{key}", self._pair(ch) + self._pair_k(ch) + self._pair_s(ch))
                )
        header.append("")

        features: list[str] = []
        for tag in ("calt", "rclt"):
            features.append(f"feature {tag} {{")
            for name in self.stage_lookups:
                features.append(f"    lookup {name};")
            features.append(f"}} {tag};")
            features.append("")

        stats = dict(self.stats)
        stats["helper_lookup_count"] = len(self.helper_lookups)
        stats["stage_lookup_count"] = len(self.stage_lookups)
        stats["total_fea_lookups"] = len(self.helper_lookups) + len(self.stage_lookups)

        fea_text = "\n".join(header + self.lines + features)
        return fea_text, stats


def _resolve_space_apos_hyphen(
    font: TTFont,
) -> tuple[list[str], list[str], list[str]]:
    cmap = font.getBestCmap()
    if cmap is None:
        raise ValueError("Font has no Unicode cmap subtable")

    spaces: list[str] = []
    for cp in (0x0020, 0x00A0, 0x202F):
        g = cmap.get(cp)
        if g is None:
            raise ValueError(f"Font missing required space codepoint U+{cp:04X}")
        if g not in spaces:
            spaces.append(g)

    apos: list[str] = []
    for cp in (0x0027, 0x2019):
        g = cmap.get(cp)
        if g is None:
            raise ValueError(f"Font missing required apostrophe codepoint U+{cp:04X}")
        if g not in apos:
            apos.append(g)

    hyphen_g = cmap.get(0x002D)
    if hyphen_g is None:
        raise ValueError("Font missing required hyphen codepoint U+002D")

    return spaces, apos, [hyphen_g]


def generate_fea(
    font: TTFont,
    base_to_silent: Mapping[str, str],
    base_to_keep: Mapping[str, str],
    space_to_noliaison: Mapping[str, str],
    char_to_glyph: Mapping[str, str] | None = None,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> tuple[str, dict[str, Any]]:
    """Compile curated French rules into an OpenType FEA script string."""
    if char_to_glyph is None:
        char_to_glyph = get_french_glyph_map(font, FRENCH_LETTERS)
    _, apos_glyphs, hyphen_glyphs = _resolve_space_apos_hyphen(font)

    builder = FeaBuilder(
        char_to_glyph=char_to_glyph,
        base_to_silent=base_to_silent,
        base_to_keep=base_to_keep,
        space_to_noliaison=space_to_noliaison,
        apos_glyphs=apos_glyphs,
        hyphen_glyphs=hyphen_glyphs,
        data_dir=data_dir,
    )
    return builder.build()


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Muet Sans OpenType FEA rules.")
    parser.add_argument("--base-font", default=str(REPO_ROOT / DEFAULT_BASE_FONT))
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--out", default=str(REPO_ROOT / "build" / "tmp" / "muet_sans.fea"))
    args = parser.parse_args()

    from scripts.font_ops import add_narrow_nbsp

    font = TTFont(args.base_font)
    char_to_glyph = get_french_glyph_map(font, FRENCH_LETTERS)
    unique_base = list(dict.fromkeys(char_to_glyph.values()))
    add_narrow_nbsp(font, width_ratio=0.55)
    base_to_silent, base_to_keep = add_silent_and_keep_glyphs(font, unique_base)
    spaces, _, _ = _resolve_space_apos_hyphen(font)
    space_to_noliaison = add_noliaison_spaces(font, spaces)

    fea_text, stats = generate_fea(
        font,
        base_to_silent=base_to_silent,
        base_to_keep=base_to_keep,
        space_to_noliaison=space_to_noliaison,
        char_to_glyph=char_to_glyph,
        data_dir=Path(args.data_dir),
    )
    font.close()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(fea_text, encoding="utf-8")
    print(f"Wrote {out_path} ({len(fea_text):,} chars)")
    print(f"Stats: {json.dumps(stats, indent=2, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
