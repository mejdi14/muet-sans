"""Independent held-out Lexique383 phonetic evaluation for Muet Sans.

Lexique383 (CC BY-SA 4.0) is NEVER used to build the font; it serves strictly
as an independent phonetic oracle to measure unweighted and frequency-weighted
character accuracy, exact-word accuracy, category breakdowns, top false
positives/negatives, and conservative handling of ambiguous homographs.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TTF = REPO_ROOT / "dist" / "MuetSans-Regular.ttf"
DEFAULT_LEXIQUE = REPO_ROOT / "data" / "raw" / "Lexique383.tsv"

WORD_RE = re.compile(r"^[a-zàâäæçéèêëîïôöœùûüÿ]+$")

CATEGORIES: tuple[str, ...] = (
    "final_s",
    "final_t",
    "final_d",
    "final_x",
    "final_z",
    "final_p",
    "final_g",
    "final_er",
    "final_e",
    "silent_h",
    "ent_3pl",
    "internal_silent",
)

# Monosyllabic French words where unaccented final -e / -es is pronounced.
MONOSYLLABIC_PRONOUNCED_E = {
    "je", "me", "te", "se", "le", "de", "ne", "ce", "que", "re", "e",
}
MONOSYLLABIC_PRONOUNCED_ES = {
    "les", "des", "mes", "tes", "ses", "ces", "es",
}
ABBREVIATIONS_SKIP = {"mme", "mlle", "mmes", "mlles", "etc", "mgr"}

# Lexique383 SAMPA-like vowels (excluding schwa ° which is checked separately).
LEX_NON_SCHWA_VOWELS = set("aeiouy29E@§15O")


def _resolve_hb_shape(cli_path: str | None) -> str:
    if cli_path:
        return cli_path
    found = shutil.which("hb-shape")
    if found:
        return found
    fallback = Path("/opt/homebrew/bin/hb-shape")
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError("hb-shape binary not found")


def shape_words_batch(hb_shape: str, font_path: Path, words: list[str]) -> list[set[int]]:
    """Shape a list of words in ONE batched ``hb-shape`` subprocess call."""
    if not words:
        return []
    payload = "\n".join(words) + "\n"
    proc = subprocess.run(
        [hb_shape, str(font_path), "--output-format=json"],
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    lines = proc.stdout.splitlines()
    if len(lines) != len(words):
        raise RuntimeError(
            f"Expected {len(words)} lines from hb-shape, got {len(lines)}"
        )
    results: list[set[int]] = []
    for word, line in zip(words, lines):
        glyphs = json.loads(line)
        wlen = len(word)
        silent_idx = {
            int(g["cl"])
            for g in glyphs
            if g["g"].endswith(".silent") and 0 <= int(g["cl"]) < wlen
        }
        results.append(silent_idx)
    return results


def oracle_silent_indices(
    ortho: str, phon: str, cgram: str, infover: str
) -> dict[int, str]:
    """Derive silent character indices and categories from a Lexique383 entry.

    Returns ``{char_index: category}`` strictly from independent Lexique383
    phonetic transcriptions while respecting French orthographic digraph
    boundaries (``ch``, ``ph``, ``sh`` = /ʃ/, palatal ``il`` = /j/).
    """
    n = len(ortho)
    if n <= 1 or not phon or ortho in ABBREVIATIONS_SKIP:
        return {}

    silent: dict[int, str] = {}

    # 1. Silent h (excluding ch, ph, and digraph sh where /ʃ/ ('S') is present)
    for i, ch in enumerate(ortho):
        if ch == "h":
            if i > 0 and ortho[i - 1] in ("c", "p"):
                continue
            if i > 0 and ortho[i - 1] == "s" and "S" in phon:
                continue
            silent[i] = "silent_h"

    # 2. Verified internal silent letters confirmed by Lexique383 phon
    if ortho.startswith("sept") and phon.startswith("sEt"):
        silent[2] = "internal_silent"
    for pat, p_offset in (
        ("compt", 3),
        ("bapt", 2),
        ("sculpt", 4),
        ("dompt", 3),
        ("exempt", 4),
        ("prompt", 4),
    ):
        idx = ortho.find(pat)
        if idx != -1 and "p" not in phon:
            silent[idx + p_offset] = "internal_silent"
    if ortho.endswith("temps") and "p" not in phon:
        silent[n - 2] = "internal_silent"
    if ortho in ("corps", "anticorps", "justaucorps") and "p" not in phon:
        silent[n - 2] = "internal_silent"
    for pat, m_offset in (("automn", 4), ("damn", 2)):
        idx = ortho.find(pat)
        if idx != -1 and "m" not in phon:
            silent[idx + m_offset] = "internal_silent"
    for pat, g_offset in (("doigt", 3), ("vingt", 3)):
        idx = ortho.find(pat)
        if idx != -1 and "g" not in phon:
            silent[idx + g_offset] = "internal_silent"
    if ortho == "longtemps" and "g" not in phon:
        silent[3] = "internal_silent"
    if ortho in ("lesquels", "lesquelles", "desquels", "desquelles") and phon[2:4] != "sk":
        silent[2] = "internal_silent"
    if ortho in ("oignon", "oignons") and phon.startswith("ON"):
        silent[1] = "internal_silent"
    if ortho in ("août", "aoûts") and phon.startswith("u"):
        silent[0] = "internal_silent"
    if ortho in ("paon", "paons", "faon", "faons", "taon", "taons") and "a" not in phon:
        silent[1] = "internal_silent"
    if ortho in ("saoul", "saouls") and "a" not in phon:
        silent[1] = "internal_silent"
    if ortho in (
        "paiement",
        "paiements",
        "remerciement",
        "remerciements",
        "dévouement",
        "dévouements",
        "gaiement",
        "maniement",
        "maniements",
        "remaniement",
        "remaniements",
    ):
        idx = ortho.find("ement")
        if idx != -1 and not phon.endswith("°m@"):
            silent[idx] = "internal_silent"
    if ortho == "monsieur" and phon == "m°sj2":
        silent[7] = "internal_silent"
        return silent
    if ortho == "messieurs" and phon == "mesj2":
        silent[7] = "internal_silent"
        silent[8] = "final_s"
        return silent
    if ortho == "fils" and phon == "fis":
        silent[2] = "internal_silent"
        return silent
    if ortho == "est" and phon == "e":
        silent[1] = "internal_silent"
        silent[2] = "final_t"
        return silent
    if ortho == "gars" and phon == "ga":
        silent[2] = "internal_silent"
        silent[3] = "final_s"
        return silent

    # 3. Word endings (mutually exclusive, longest/most specific first)
    if ortho.endswith("ent") and n >= 4:
        if cgram in ("VER", "AUX") and "3p" in infover:
            silent[n - 3] = "ent_3pl"
            silent[n - 2] = "ent_3pl"
            silent[n - 1] = "ent_3pl"
        elif not phon.endswith(("t", "d")):
            silent[n - 1] = "final_t"
    elif ortho.endswith("ers") and n >= 4:
        if not phon.endswith(("s", "z")):
            silent[n - 1] = "final_s"
        if phon.endswith(("e", "2")):
            silent[n - 2] = "final_er"
    elif ortho.endswith("er") and n >= 3:
        if phon.endswith("e"):
            silent[n - 1] = "final_er"
    elif ortho in MONOSYLLABIC_PRONOUNCED_ES:
        if not phon.endswith(("s", "z")):
            silent[n - 1] = "final_s"
    elif ortho.endswith("es") and n >= 4:
        # Intervocalic -se- / -ce- / -xe- / -ze- stems end in s/z from the stem, not final -s.
        s_pronounced = (
            not ortho.endswith(("ces", "ses", "xes", "zes"))
            and phon.endswith(("s", "z"))
        )
        if not s_pronounced:
            silent[n - 1] = "final_s"
        silent[n - 2] = "final_e"
    elif ortho.endswith("e"):
        if ortho not in MONOSYLLABIC_PRONOUNCED_E:
            if (
                phon[-1] not in LEX_NON_SCHWA_VOWELS
                or ortho.endswith(
                    ("ée", "ie", "ue", "ye", "oe", "ae", "aie", "oie", "uie", "eue")
                )
            ):
                silent[n - 1] = "final_e"
    elif ortho.endswith("s"):
        if not phon.endswith(("s", "z")):
            silent[n - 1] = "final_s"
            stem = ortho[:-1]
            if stem.endswith("t") and not phon.endswith(("t", "ts", "tz")):
                silent[n - 2] = "final_t"
                if stem.endswith("ct") and not phon.endswith(("k", "kt")):
                    silent[n - 3] = "internal_silent"
            elif stem.endswith("d") and not phon.endswith(("d", "ds", "dz", "t", "ts")):
                silent[n - 2] = "final_d"
            elif stem.endswith("p") and not phon.endswith(("p", "ps", "pz")):
                silent[n - 2] = "final_p"
            elif stem.endswith("g") and not phon.endswith(("g", "G", "gs", "Gs")):
                silent[n - 2] = "final_g"
            elif stem.endswith("c") and not phon.endswith(("k", "s", "g", "ks")):
                silent[n - 2] = "internal_silent"
            elif stem.endswith("f") and not phon.endswith(("f", "v", "fs")):
                silent[n - 2] = "internal_silent"
            elif stem.endswith("l") and not phon.endswith(("l", "j", "ls", "lz", "js")):
                silent[n - 2] = "internal_silent"
            elif stem.endswith("b") and not phon.endswith(("b", "bs", "bz")):
                silent[n - 2] = "internal_silent"
    elif ortho.endswith("t"):
        if phon[-1] != "t":
            silent[n - 1] = "final_t"
            if ortho.endswith("ct") and not phon.endswith("k"):
                silent[n - 2] = "internal_silent"
    elif ortho.endswith("d"):
        if phon[-1] != "d":
            silent[n - 1] = "final_d"
    elif ortho.endswith("x"):
        if phon[-1] not in ("s", "z", "k", "g") and not phon.endswith(("ks", "gz")):
            silent[n - 1] = "final_x"
    elif ortho.endswith("z"):
        if phon[-1] not in ("z", "s"):
            silent[n - 1] = "final_z"
    elif ortho.endswith("p"):
        if phon[-1] != "p":
            silent[n - 1] = "final_p"
    elif ortho.endswith("g"):
        if phon[-1] not in ("g", "G"):
            silent[n - 1] = "final_g"
    elif ortho.endswith("c"):
        if phon[-1] not in ("k", "s", "g"):
            silent[n - 1] = "internal_silent"
    elif ortho.endswith("f"):
        if phon[-1] not in ("f", "v"):
            silent[n - 1] = "internal_silent"
    elif ortho.endswith("l"):
        if phon[-1] not in ("l", "j"):
            silent[n - 1] = "internal_silent"
    elif ortho.endswith("b"):
        if phon[-1] != "b":
            silent[n - 1] = "internal_silent"

    return silent


def classify_fp_char(ortho: str, idx: int) -> str:
    """Assign a false-positive character index to one of the 12 report categories."""
    n = len(ortho)
    ch = ortho[idx]
    if ch == "h":
        return "silent_h"
    if ortho.endswith("ent") and idx >= n - 3:
        return "ent_3pl" if idx < n - 1 else "final_t"
    if (ortho.endswith("er") and idx == n - 1) or (ortho.endswith("ers") and idx == n - 2):
        return "final_er"
    if idx == n - 1 and ch in ("s", "t", "d", "x", "z", "p", "g", "e"):
        return f"final_{ch}"
    if ortho.endswith("es") and idx == n - 2:
        return "final_e"
    if ortho.endswith("s") and idx == n - 2 and ch in ("t", "d", "p", "g"):
        return f"final_{ch}"
    return "internal_silent"


def format_bracketed(text: str, indices: set[int]) -> str:
    return "".join(f"[{ch}]" if i in indices else ch for i, ch in enumerate(text))


def load_lexique(lexique_path: Path) -> tuple[list[dict], list[dict]]:
    """Load Lexique383 and split unambiguous words from ambiguous homographs."""
    grouped: dict[str, list[tuple[str, str, str, float]]] = defaultdict(list)
    with lexique_path.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            ortho = row["ortho"].strip().lower()
            if not ortho or not WORD_RE.fullmatch(ortho):
                continue
            phon = row["phon"].strip()
            cgram = row["cgram"].strip()
            infover = row["infover"].strip()
            freq = float(row["freqfilms2"] or 0.0) + float(row["freqlivres"] or 0.0)
            grouped[ortho].append((phon, cgram, infover, freq))

    unambiguous: list[dict] = []
    homographs: list[dict] = []

    for ortho, entries in grouped.items():
        total_freq = sum(e[3] for e in entries)
        by_phon_freq: dict[str, float] = defaultdict(float)
        by_phon_entries: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
        for phon, cgram, infover, freq in entries:
            by_phon_freq[phon] += freq
            by_phon_entries[phon].append((cgram, infover, freq))

        sig_phons = [
            p for p, pf in by_phon_freq.items() if total_freq > 0 and (pf / total_freq) > 0.10
        ]
        if len(sig_phons) > 1:
            variants = []
            for p in sorted(sig_phons, key=lambda ph: -by_phon_freq[ph]):
                dom_cg, dom_iv, _ = max(by_phon_entries[p], key=lambda e: e[2])
                variants.append(
                    {
                        "phon": p,
                        "cgram": dom_cg,
                        "infover": dom_iv,
                        "freq": by_phon_freq[p],
                        "share": by_phon_freq[p] / total_freq,
                    }
                )
            homographs.append(
                {
                    "ortho": ortho,
                    "freq": total_freq,
                    "variants": variants,
                }
            )
            continue

        dom_phon = max(by_phon_freq.items(), key=lambda kv: kv[1])[0]
        dom_cg, dom_iv, _ = max(by_phon_entries[dom_phon], key=lambda e: e[2])
        unambiguous.append(
            {
                "ortho": ortho,
                "phon": dom_phon,
                "cgram": dom_cg,
                "infover": dom_iv,
                "freq": total_freq,
            }
        )

    unambiguous.sort(key=lambda r: (-r["freq"], r["ortho"]))
    homographs.sort(key=lambda r: (-r["freq"], r["ortho"]))
    return unambiguous, homographs


def _compute_rate_metrics(tp: float, fp: float, fn: float, tn: float) -> dict[str, float]:
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "fpr": fpr,
        "fnr": fnr,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def evaluate(
    ttf_path: Path,
    lexique_path: Path,
    top_n: int,
    hb_shape_bin: str,
) -> dict:
    unambig_all, homographs = load_lexique(lexique_path)
    eval_words = unambig_all[:top_n]

    word_strings = [w["ortho"] for w in eval_words]
    predicted_list = shape_words_batch(hb_shape_bin, ttf_path, word_strings)

    uw_tp = uw_fp = uw_fn = uw_tn = 0
    fw_tp = fw_fp = fw_fn = fw_tn = 0.0
    uw_exact = 0
    fw_exact = 0.0
    total_freq = 0.0

    cat_uw = {c: {"tp": 0, "fp": 0, "fn": 0} for c in CATEGORIES}
    cat_fw = {c: {"tp": 0.0, "fp": 0.0, "fn": 0.0} for c in CATEGORIES}

    fp_words: list[dict] = []
    fn_words: list[dict] = []

    for rec, pred_set in zip(eval_words, predicted_list):
        ortho = rec["ortho"]
        freq = rec["freq"]
        total_freq += freq
        oracle_map = oracle_silent_indices(ortho, rec["phon"], rec["cgram"], rec["infover"])
        exp_set = set(oracle_map.keys())

        c_tp = len(exp_set & pred_set)
        c_fp = len(pred_set - exp_set)
        c_fn = len(exp_set - pred_set)
        c_tn = len(ortho) - c_tp - c_fp - c_fn

        uw_tp += c_tp
        uw_fp += c_fp
        uw_fn += c_fn
        uw_tn += c_tn

        fw_tp += c_tp * freq
        fw_fp += c_fp * freq
        fw_fn += c_fn * freq
        fw_tn += c_tn * freq

        if exp_set == pred_set:
            uw_exact += 1
            fw_exact += freq

        for idx, cat in oracle_map.items():
            if idx in pred_set:
                cat_uw[cat]["tp"] += 1
                cat_fw[cat]["tp"] += freq
            else:
                cat_uw[cat]["fn"] += 1
                cat_fw[cat]["fn"] += freq

        for idx in pred_set - exp_set:
            cat = classify_fp_char(ortho, idx)
            cat_uw[cat]["fp"] += 1
            cat_fw[cat]["fp"] += freq

        if c_fp > 0:
            fp_words.append(
                {
                    "ortho": ortho,
                    "phon": rec["phon"],
                    "cgram": rec["cgram"],
                    "freq": round(freq, 2),
                    "fp_count": c_fp,
                    "expected": format_bracketed(ortho, exp_set),
                    "predicted": format_bracketed(ortho, pred_set),
                }
            )
        if c_fn > 0:
            fn_words.append(
                {
                    "ortho": ortho,
                    "phon": rec["phon"],
                    "cgram": rec["cgram"],
                    "freq": round(freq, 2),
                    "fn_count": c_fn,
                    "expected": format_bracketed(ortho, exp_set),
                    "predicted": format_bracketed(ortho, pred_set),
                }
            )

    fp_words.sort(key=lambda r: (-r["freq"], r["ortho"]))
    fn_words.sort(key=lambda r: (-r["freq"], r["ortho"]))

    # Ambiguous homograph evaluation
    hom_strings = [h["ortho"] for h in homographs]
    hom_preds = shape_words_batch(hb_shape_bin, ttf_path, hom_strings)
    hom_report_rows: list[dict] = []
    var_total = 0
    var_kept = 0
    inv_total = 0
    inv_faded = 0

    for h, pred_set in zip(homographs, hom_preds):
        ortho = h["ortho"]
        per_var_sets = [
            set(oracle_silent_indices(ortho, v["phon"], v["cgram"], v["infover"]).keys())
            for v in h["variants"]
        ]
        invariant_silent = set.intersection(*per_var_sets) if per_var_sets else set()
        any_silent = set.union(*per_var_sets) if per_var_sets else set()
        variable_indices = any_silent - invariant_silent

        kept_var = len(variable_indices - pred_set)
        faded_var = len(variable_indices & pred_set)
        var_total += len(variable_indices)
        var_kept += kept_var
        inv_total += len(invariant_silent)
        inv_faded += len(invariant_silent & pred_set)

        hom_report_rows.append(
            {
                "ortho": ortho,
                "freq": round(h["freq"], 2),
                "variants": [
                    f"{v['phon']}({v['share']:.0%})" for v in h["variants"]
                ],
                "predicted": format_bracketed(ortho, pred_set),
                "variable_indices": sorted(variable_indices),
                "variable_faded": sorted(variable_indices & pred_set),
                "conservative": faded_var == 0,
            }
        )

    cat_metrics = {}
    for cat in CATEGORIES:
        uw = cat_uw[cat]
        fw = cat_fw[cat]
        uw_p = uw["tp"] / (uw["tp"] + uw["fp"]) if (uw["tp"] + uw["fp"]) else 1.0
        uw_r = uw["tp"] / (uw["tp"] + uw["fn"]) if (uw["tp"] + uw["fn"]) else 1.0
        uw_f1 = (2 * uw_p * uw_r / (uw_p + uw_r)) if (uw_p + uw_r) else 0.0
        fw_p = fw["tp"] / (fw["tp"] + fw["fp"]) if (fw["tp"] + fw["fp"]) else 1.0
        fw_r = fw["tp"] / (fw["tp"] + fw["fn"]) if (fw["tp"] + fw["fn"]) else 1.0
        fw_f1 = (2 * fw_p * fw_r / (fw_p + fw_r)) if (fw_p + fw_r) else 0.0
        cat_metrics[cat] = {
            "unweighted": {"precision": uw_p, "recall": uw_r, "f1": uw_f1, **uw},
            "freq_weighted": {"precision": fw_p, "recall": fw_r, "f1": fw_f1, **fw},
        }

    return {
        "ttf": str(ttf_path),
        "lexique": str(lexique_path),
        "evaluated_words": len(eval_words),
        "total_unambiguous_corpus": len(unambig_all),
        "total_frequency_mass": total_freq,
        "unweighted": {
            **_compute_rate_metrics(uw_tp, uw_fp, uw_fn, uw_tn),
            "exact_words": uw_exact,
            "exact_word_rate": uw_exact / len(eval_words) if eval_words else 0.0,
        },
        "freq_weighted": {
            **_compute_rate_metrics(fw_tp, fw_fp, fw_fn, fw_tn),
            "exact_word_rate": fw_exact / total_freq if total_freq else 0.0,
        },
        "categories": cat_metrics,
        "top_false_positives": fp_words[:25],
        "top_false_negatives": fn_words[:25],
        "ambiguous_homographs": {
            "count": len(homographs),
            "variable_positions_total": var_total,
            "variable_positions_kept": var_kept,
            "conservative_non_fading_rate": (var_kept / var_total) if var_total else 1.0,
            "invariant_silent_total": inv_total,
            "invariant_silent_faded": inv_faded,
            "words": hom_report_rows,
        },
    }


def print_report(report: dict) -> None:
    uw = report["unweighted"]
    fw = report["freq_weighted"]
    print(f"=== Lexique383 Held-Out Evaluation ({Path(report['ttf']).name}) ===")
    print(
        f"Evaluated: top {report['evaluated_words']:,} unambiguous single words "
        f"(corpus total: {report['total_unambiguous_corpus']:,}, "
        f"freq mass: {report['total_frequency_mass']:,.1f})"
    )
    print(
        f"\n[Unweighted]  Exact word: {uw['exact_words']:,}/{report['evaluated_words']:,} "
        f"({uw['exact_word_rate']:.2%}) | "
        f"P={uw['precision']:.2%}  R={uw['recall']:.2%}  F1={uw['f1']:.2%} | "
        f"FPR={uw['fpr']:.3%}  FNR={uw['fnr']:.2%}"
    )
    print(
        f"[Freq-Wtd]    Exact word: {fw['exact_word_rate']:.2%} | "
        f"P={fw['precision']:.2%}  R={fw['recall']:.2%}  F1={fw['f1']:.2%} | "
        f"FPR={fw['fpr']:.3%}  FNR={fw['fnr']:.2%}"
    )

    print("\nCategory Breakdown (Unweighted | Frequency-Weighted):")
    print(
        f"  {'Category':16s} | {'UW Prec':>7s} {'UW Rec':>7s} {'UW F1':>7s} "
        f"{'(TP/FP/FN)':>16s} | {'FW Prec':>7s} {'FW Rec':>7s} {'FW F1':>7s}"
    )
    print("  " + "-" * 86)
    for cat in CATEGORIES:
        u = report["categories"][cat]["unweighted"]
        f = report["categories"][cat]["freq_weighted"]
        counts = f"{u['tp']}/{u['fp']}/{u['fn']}"
        print(
            f"  {cat:16s} | {u['precision']:7.2%} {u['recall']:7.2%} {u['f1']:7.2%} "
            f"{counts:>16s} | {f['precision']:7.2%} {f['recall']:7.2%} {f['f1']:7.2%}"
        )

    print("\nTop 25 Highest-Frequency False Positives:")
    if not report["top_false_positives"]:
        print("  (none)")
    for row in report["top_false_positives"]:
        print(
            f"  {row['ortho']:16s} freq={row['freq']:8.2f} phon={row['phon']:12s} "
            f"exp={row['expected']:18s} got={row['predicted']}"
        )

    print("\nTop 25 Highest-Frequency False Negatives:")
    if not report["top_false_negatives"]:
        print("  (none)")
    for row in report["top_false_negatives"]:
        print(
            f"  {row['ortho']:16s} freq={row['freq']:8.2f} phon={row['phon']:12s} "
            f"exp={row['expected']:18s} got={row['predicted']}"
        )

    hom = report["ambiguous_homographs"]
    print(
        f"\nAmbiguous Homographs (>10% share per variant): {hom['count']} words | "
        f"Conservative non-fading on variable chars: "
        f"{hom['variable_positions_kept']}/{hom['variable_positions_total']} "
        f"({hom['conservative_non_fading_rate']:.2%})"
    )
    for row in hom["words"][:20]:
        status = "KEEP" if row["conservative"] else "FADED_VAR"
        print(
            f"  {row['ortho']:14s} freq={row['freq']:6.2f} [{status:9s}] "
            f"got={row['predicted']:16s} variants={', '.join(row['variants'])}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate Muet Sans accuracy against held-out Lexique383."
    )
    parser.add_argument(
        "--ttf",
        default=str(DEFAULT_TTF),
        help="Path to compiled MuetSans TTF (default: dist/MuetSans-Regular.ttf)",
    )
    parser.add_argument(
        "--lexique",
        default=str(DEFAULT_LEXIQUE),
        help="Path to Lexique383.tsv (default: data/raw/Lexique383.tsv)",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=10000,
        help="Number of top-frequency unambiguous words to evaluate (default: 10000)",
    )
    parser.add_argument("--json-out", help="Optional path to write JSON report")
    parser.add_argument("--hb-shape", help="Optional explicit path to hb-shape")
    args = parser.parse_args()

    ttf_path = Path(args.ttf)
    lexique_path = Path(args.lexique)
    if not ttf_path.exists():
        print(f"Error: TTF not found: {ttf_path}", file=sys.stderr)
        return 2
    if not lexique_path.exists():
        print(f"Error: Lexique383.tsv not found: {lexique_path}", file=sys.stderr)
        return 2

    hb_shape_bin = _resolve_hb_shape(args.hb_shape)
    report = evaluate(ttf_path, lexique_path, args.top_n, hb_shape_bin)
    print_report(report)

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nWrote JSON report to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
