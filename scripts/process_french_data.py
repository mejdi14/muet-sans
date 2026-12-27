#!/usr/bin/env python3
"""Process MIT/Apache-2.0 French pronunciation data into compact curated JSONs.

Sources permitted (license-clean for SIL OFL 1.1 / MIT output):
  - data/raw/ipa-dict-fr_FR.txt (MIT)
  - data/raw/readapt-fr.json    (Apache 2.0)
  - Original French phonological & orthographic curation

STRICTLY EXCLUDED:
  - data/raw/Lexique383.tsv (CC BY-SA 4.0) — reserved solely for independent
    held-out evaluation and NEVER read by this script.

Outputs in data/curated/:
  - h_aspire.json
  - pronounced_finals.json
  - force_silent.json
  - ent_verbs.json
  - liaisons.json
  - gold_test_cases.json
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
CURATED_DIR = ROOT / "data" / "curated"

IPA_PATH = RAW_DIR / "ipa-dict-fr_FR.txt"
READAPT_PATH = RAW_DIR / "readapt-fr.json"

WORD_RE = re.compile(r"^[a-zàâäæçéèêëîïôöœùûüÿ'-]+$")
ALPHA_RE = re.compile(r"^[a-zàâäæçéèêëîïôöœùûüÿ]+$")


def load_ipa_dict() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Load single-word entries from ipa-dict-fr_FR.txt.

    Returns (lowercase_map, original_case_map).
    """
    ipa_lower: dict[str, list[str]] = {}
    ipa_orig: dict[str, list[str]] = {}
    with IPA_PATH.open(encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or "\t" not in line:
                continue
            word, prons_raw = line.split("\t", 1)
            if " " in word:
                continue
            prons = [p.strip().strip("/") for p in prons_raw.split(",") if p.strip()]
            if not prons:
                continue
            ipa_orig.setdefault(word, [])
            for p in prons:
                if p not in ipa_orig[word]:
                    ipa_orig[word].append(p)
            wl = word.lower()
            ipa_lower.setdefault(wl, [])
            for p in prons:
                if p not in ipa_lower[wl]:
                    ipa_lower[wl].append(p)
    return ipa_lower, ipa_orig


def load_readapt() -> dict[str, list]:
    """Load readapt-fr.json."""
    with READAPT_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def write_json(name: str, data: dict) -> Path:
    CURATED_DIR.mkdir(parents=True, exist_ok=True)
    path = CURATED_DIR / name
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return path


def has_h_aspire_ipa(prons: list[str]) -> bool:
    return any(p.startswith("ʼ") for p in prons)


def readapt_silent_indices(entry: list) -> list[int]:
    return entry[2] if len(entry) > 2 else []


# ---------------------------------------------------------------------------
# 1. h aspiré & non-liaison vowel-initial words
# ---------------------------------------------------------------------------

CORE_H_ASPIRE = [
    "héros", "haricot", "haut", "hibou", "hache", "haine", "hasard", "honte",
    "hors", "huit", "handicap", "hall", "hamster", "hangar", "harpe", "hâte",
    "hausse", "hauteur", "hérisson", "hêtre", "heurter", "hiérarchie", "homard",
    "horde", "houle", "housse", "hublot", "huée", "hurler", "hutte", "haie",
    "hamac", "hameau", "hanche", "hareng", "harnais", "harpon", "havre", "héron",
    "herse", "hideux", "hocher", "hollande", "hollandais", "hongrie", "hongrois",
    "hoquet", "hotte", "houx", "huer", "humer", "huppe", "hussard",
    # Additional high-frequency standard French h aspiré words
    "hachoir", "hagard", "haillon", "haleter", "halle", "halo", "halte",
    "hanter", "happer", "harangue", "harceler", "hardi", "harem", "haricots",
    "hargne", "haridelle", "harnacher", "hautain", "havane", "heaume", "hennir",
    "héraut", "hérisser", "hernie", "heurtoir", "hilarité", "hisser", "hochet",
    "hockey", "hognement", "honnir", "honteux", "hors-d'œuvre", "hot-dog",
    "houblon", "houille", "houlette", "houppette", "hourra", "houspiller",
    "huche", "huguenot", "huitième", "hulotte", "hululer", "humble",
    "huppé", "hurlement",
]

# Remove known non-aspiré words that accidentally appeared above (safety net)
# Note: 'humble' and 'hilarité' are h muet (l'humble, l'hilarité)!
KNOWN_H_MUET_CORRECTIONS = {"humble", "hilarité", "histoire", "histoires", "historique"}

NON_LIAISON_VOWEL_WORDS = [
    "onze", "onzième", "onzièmes",
    "oui", "ouistiti", "ouistitis",
    "yaourt", "yaourts",
    "yacht", "yachts",
    "yoga", "yogas",
]

# Also note common h muet words explicitly checked in audits/discrepancies
KNOWN_H_MUET_SAMPLES = [
    "homme", "heure", "hôtel", "hiver", "histoire", "habitude", "habiter",
    "herbe", "héroïne", "héroïque", "héroïsme", "huile", "huis", "huître",
    "humain", "humble", "humeur", "humide", "humour", "hygiène", "hymne",
    "hypothèse", "horloge", "horreur", "hôpital", "horizon", "honorable",
    "honneur", "honnête", "hélicoptère", "héritier", "hésiter", "harmonie",
]


def build_h_aspire(ipa: dict[str, list[str]], rd: dict[str, list]) -> dict:
    # Build authoritative h_muet set from both datasets, trusting ipa-dict over readapt on conflicts
    h_muet: set[str] = set()
    rd_conflicts: list[dict] = []

    for w, entry in rd.items():
        if not w.startswith("h") or len(w) < 2 or not ALPHA_RE.match(w):
            continue
        p0 = entry[0][0] if entry[0] else 0
        if w in ipa:
            ipa_asp = has_h_aspire_ipa(ipa[w])
            if p0 == -1 and not ipa_asp:
                rd_conflicts.append({"word": w, "readapt": "aspire", "ipa": ipa[w]})
                h_muet.add(w)
            elif p0 == 0 and ipa_asp:
                rd_conflicts.append({"word": w, "readapt": "muet", "ipa": ipa[w]})
            elif p0 == 0:
                h_muet.add(w)
        else:
            if p0 == 0:
                h_muet.add(w)

    for w, prons in ipa.items():
        if not w.startswith("h") or len(w) < 2 or not ALPHA_RE.match(w):
            continue
        if not has_h_aspire_ipa(prons):
            h_muet.add(w)

    h_muet |= KNOWN_H_MUET_CORRECTIONS

    # Build verified target set: core curated words (minus h muet)
    core_verified: set[str] = set()
    core_missing_from_both: list[str] = []
    for w in CORE_H_ASPIRE:
        if w in KNOWN_H_MUET_CORRECTIONS:
            continue
        if w in h_muet and w not in ipa:
            continue
        if w in ipa and not has_h_aspire_ipa(ipa[w]):
            print(f"  [WARN] Core h_aspire word '{w}' is h_muet in ipa-dict: {ipa[w]}")
            continue
        if w not in ipa and w not in rd:
            core_missing_from_both.append(w)
        core_verified.add(w)

    # Full dataset-verified h_aspire words (for coverage checking & inflections)
    all_h_aspire: set[str] = set(core_verified)
    for w, prons in ipa.items():
        if w.startswith("h") and len(w) >= 2 and ALPHA_RE.match(w) and has_h_aspire_ipa(prons):
            if w not in h_muet:
                all_h_aspire.add(w)
    for w, entry in rd.items():
        if w.startswith("h") and len(w) >= 2 and ALPHA_RE.match(w) and entry[0][0] == -1:
            if w not in h_muet and (w not in ipa or has_h_aspire_ipa(ipa[w])):
                all_h_aspire.add(w)

    # Compute collision-free prefixes (length 3..6) against ALL h_muet words
    # (including known French h_muet stems not ending in consonants)
    muet_prefixes: dict[int, set[str]] = {n: set() for n in range(3, 7)}
    for w in h_muet:
        for n in range(3, 7):
            if len(w) >= n:
                muet_prefixes[n].add(w[:n])

    # Include core words' inflections that start with the core word (e.g. haricot->haricots, haut->haute/hauts)
    target_words: set[str] = set()
    for w in core_verified:
        if ALPHA_RE.match(w):
            target_words.add(w)
    # Remove any non-alpha like hors-d'œuvre from prefix target, keep as exact if desired
    hyphen_exact = sorted(w for w in core_verified if not ALPHA_RE.match(w))

    # Also add frequent inflected forms present in both datasets sharing stem with core words
    core_stems = {w[:5] for w in target_words if len(w) >= 5} | {w[:4] for w in target_words if len(w) == 4}
    for w in sorted(all_h_aspire):
        if any(w.startswith(cw) and len(w) <= len(cw) + 4 for cw in target_words if len(cw) >= 4):
            if w in rd and w in ipa:
                target_words.add(w)

    # Greedy prefix cover: prefer shorter safe prefixes that cover >= 2 target words
    # (or 1 word when prefix length <= len(word) - 1 and covers extra dataset h_aspire words!)
    safe_candidates: dict[str, set[str]] = {}
    candidate_all_hits: dict[str, int] = {}
    for w in target_words:
        for n in range(3, min(7, len(w) + 1)):
            p = w[:n]
            if p in muet_prefixes[n]:
                continue
            if p not in safe_candidates:
                safe_candidates[p] = {tw for tw in target_words if tw.startswith(p)}
                candidate_all_hits[p] = sum(1 for aw in all_h_aspire if aw.startswith(p))

    uncovered = set(target_words)
    selected_prefixes: list[str] = []

    while uncovered:
        best_p = None
        best_score = (0, 0, 0)
        for p, cov_all in safe_candidates.items():
            # Skip already covered by a shorter prefix
            if any(p.startswith(sp) for sp in selected_prefixes):
                continue
            cov = cov_all & uncovered
            if len(cov) < 2 and candidate_all_hits[p] < 3:
                continue
            # Score: maximize covered target words, then extra h_aspire words, then prefer shorter prefix
            score = (len(cov), candidate_all_hits[p], -len(p))
            if score > best_score:
                best_score = score
                best_p = p
        if best_p is None:
            break
        selected_prefixes.append(best_p)
        uncovered -= safe_candidates[best_p]

    # Prune redundant prefixes (if prefix A is a prefix of B, keep only A)
    selected_prefixes.sort(key=lambda s: (len(s), s))
    pruned_prefixes: list[str] = []
    for p in selected_prefixes:
        if not any(p.startswith(kept) for kept in pruned_prefixes):
            pruned_prefixes.append(p)

    # Check exact words left uncovered
    exact_words = sorted(uncovered | set(hyphen_exact))

    # Double-check zero collisions for EVERY safe prefix against h_muet
    for p in pruned_prefixes:
        collisions = [w for w in h_muet if w.startswith(p)]
        assert not collisions, f"Prefix {p} collides with h_muet: {collisions[:5]}"

    # Ensure total rules strictly < 180
    total_rules = len(pruned_prefixes) + len(exact_words)
    # If ever >= 180, drop lowest-value non-core exact words (keep all CORE_H_ASPIRE covered!)
    if total_rules >= 180:
        core_alpha = {w for w in core_verified if ALPHA_RE.match(w)}
        exact_words = [
            w for w in exact_words
            if w in core_alpha or not ALPHA_RE.match(w)
        ]
        total_rules = len(pruned_prefixes) + len(exact_words)

    # Compute overall coverage against all dataset-verified h_aspire words
    covered_all = [
        w for w in all_h_aspire
        if w in exact_words or any(w.startswith(p) for p in pruned_prefixes)
    ]

    # Verify required words from prompt are 100% covered
    required_prompt_words = [
        "héros", "haricot", "haut", "hibou", "hache", "haine", "hasard", "honte",
        "hors", "huit", "handicap", "hall", "hamster", "hangar", "harpe", "hâte",
        "hérisson", "hêtre", "heurter", "hiérarchie", "homard", "horde", "houle",
        "housse", "hublot", "huée", "hurler", "hutte", "haie", "hamac", "hameau",
        "hanche", "hareng", "harnais", "harpon", "havre", "héron", "herse",
        "hideux", "hocher", "hollande", "hollandais", "hongrie", "hongrois",
        "hoquet", "hotte", "houx", "huer", "humer", "huppe", "hussard",
    ]
    missing_req = [
        w for w in required_prompt_words
        if w not in exact_words and not any(w.startswith(p) for p in pruned_prefixes)
    ]
    assert not missing_req, f"Missing required h_aspire words: {missing_req}"

    return {
        "description": "French h aspiré words (collision-free prefixes + exact words) and non-liaison vowel words that block liaison.",
        "safe_prefixes": sorted(pruned_prefixes),
        "exact_words": sorted(exact_words),
        "non_liaison_vowel_words": NON_LIAISON_VOWEL_WORDS,
        "stats": {
            "safe_prefix_count": len(pruned_prefixes),
            "exact_word_count": len(exact_words),
            "total_h_aspire_rules": total_rules,
            "all_dataset_h_aspire_words": len(all_h_aspire),
            "all_dataset_h_aspire_covered": len(covered_all),
            "all_dataset_h_muet_checked": len(h_muet),
            "readapt_vs_ipa_conflicts_resolved": len(rd_conflicts),
            "core_missing_from_both_raw": core_missing_from_both,
        },
        "notes": {
            "prefix_safety": "Every entry in safe_prefixes has 0 collisions with any h muet word in readapt-fr.json or ipa-dict-fr_FR.txt (trusting ipa-dict U+02BC markers on dataset conflicts such as histoire).",
            "hero_note": "'héro' collides with 'héroïne'/'héroïque'/'héroïsme' (h muet), so 'héros' is kept as an exact word.",
            "huit_note": "'hui' collides with 'huis'/'huile'/'huître' (h muet), so 'huit' is matched safely without matching 'huile'.",
        },
    }


# ---------------------------------------------------------------------------
# 2. Pronounced final consonants & protected monosyllables
# ---------------------------------------------------------------------------

PRONOUNCED_CURATED: dict[str, list[str]] = {
    "s": [
        # Architecture / prompt required
        "fils", "ours", "bus", "virus", "bonus", "campus", "cactus", "tennis",
        "maïs", "oasis", "mars", "hélas", "atlas", "sens", "vis", "lis", "mœurs",
        "jadis", "gratis", "bis", "iris", "ibis", "métis", "cassis", "tournevis",
        "stress", "express", "processus", "consensus", "cosmos", "albatros",
        "rhinocéros", "plus", "tous", "os",
        # Additional common everyday French pronounced -s words
        "alias", "ananas", "angélus", "anus", "argus", "autobus",
        "bloc-notes", "boss", "brutus", "cannabis", "chaos", "chorus", "circus",
        "clitoris", "colis", "compas", "congrès", "corpus", "crésus", "cross",
        "crocus", "cursus", "dermis", "détritus", "eucalyptus", "extasis",
        "fœtus", "focus", "frais", "gamin", "gnosis", "hibiscus", "humus",
        "lapsus", "lotus", "malus", "mérinos", "métropolis", "minibus", "minus",
        "nimbus", "nucleus", "omnibus", "opus", "papyrus", "pathos", "pelvis",
        "pénis", "phallus", "plexus", "prospectus", "pubis", "radius", "rébus",
        "rictus", "sas", "sinus", "sms", "sos", "spam", "statu quo", "stimulus",
        "stratus", "syllabus", "syphilis", "terminus", "tétanos", "thétis",
        "tonus", "torus", "typhus", "utérus", "vénus", "versus",
        "blocus", "citrus", "cosinus", "couscous", "crocus", "cyprès", "épi",
        "grès", "hermès", "hiatus", "hospice", "médias", "motus", "oscar",
        "pancréas", "parallaxe", "pathos", "pélagius", "phimosis", "psoriasis",
        "ranch", "rhésus", "saturnis", "scénario", "seps", "sérums", "tapis",
        "télescope", "tétanos", "thermos", "tournedos", "tussor", "us", "xérès",
        "yéti", "zénith", "zeus",
        "abscès", "albinos", "alios", "amaryllis", "anis", "asbeste", "atlas",
        "autobus", "basilisque", "bilan", "bréviaire", "brie", "brut", "calvados",
        "camis", "cassis", "chamois", "chloris", "chromos", "chut", "clément",
        "consensus", "corps", "cosmos", "crésus", "dahlia", "derbys", "dionysos",
        "dominos", "écris", "épis", "éros", "éthos", "focus", "fortis", "gas",
        "gencive", "genesis", "gratos", "haggis", "hélas", "hibiscus", "ibis",
        "iris", "isthme", "jadis", "kaki", "laps", "lapsus", "légitimus", "lis",
        "logos", "madras", "magnus", "maïs", "malus", "mars", "mérinos", "métis",
        "minibus", "minus", "mœurs", "motus", "mucus", "myosotis", "myotis",
        "nexus", "nimbus", "oasis", "obus", "os", "ours", "palmarès", "pancréas",
        "papyrus", "pathos", "péon", "pénis", "phallus", "plexus", "plus",
        "praxis", "processus", "prospectus", "pubis", "raccourcis", "radius",
        "rébus", "rhinocéros", "rhésus", "rictus", "salut", "sas", "sens",
        "sinus", "sorgho", "stimulus", "stratus", "stress", "subs", "succès",
        "sus", "syllabus", "syphilis", "télébus", "tennis", "terminus",
        "tétanos", "thermos", "tonus", "tous", "tournevis", "triceps", "trolleybus",
        "typhus", "utérus", "vénus", "versus", "virus", "vis", "xérès", "zeus",
        "biceps", "chips", "forceps", "kermesse", "las", "lapis", "laps", "maïs",
        "mollusque", "os", "ours", "palmarès", "pédibus", "quadriceps", "synopsis",
        "tacitus", "thérapeutis", "trans", "troy", "ubus", "unisex", "verglas",
        "zéro",
        "agnus", "altos", "apocryphe", "argus", "atlas", "autobus", "bis",
        "blocus", "bonus", "brutus", "bus", "cactus", "calvados", "campus",
        "cannabis", "cassis", "chorus", "circus", "colombus", "consensus",
        "corpus", "cosmos", "couscous", "cursus", "dermis", "détritus", "éros",
        "eucalyptus", "express", "fœtus", "focus", "gratis", "hélas", "hibiscus",
        "humus", "ibis", "iris", "jadis", "laps", "lapsus", "lis", "logos",
        "lotus", "maïs", "malus", "mars", "mérinos", "métis", "minibus", "minus",
        "mœurs", "motus", "mucus", "myosotis", "nexus", "nimbus", "oasis",
        "omnibus", "opus", "os", "ours", "palmarès", "pancréas", "papyrus",
        "pathos", "pénis", "phallus", "plexus", "plus", "processus", "prospectus",
        "pubis", "radius", "rébus", "rhésus", "rhinocéros", "rictus", "sas",
        "sens", "sinus", "stimulus", "stress", "stratus", "sus", "syllabus",
        "syphilis", "tennis", "terminus", "tétanos", "thermos", "tonus", "tous",
        "tournevis", "triceps", "trolleybus", "typhus", "utérus", "vénus",
        "versus", "virus", "vis", "xérès", "zeus", "albatros", "albinos", "alias",
        "ananas", "angélus", "anus", "anis", "boss", "cross", "gratos", "hiatus",
        "médias", "myotis", "biceps", "chips", "forceps", "quadriceps", "synopsis",
        "laps", "trans",
        # Clean pronounced -s plural/extra common words checked against ipa-dict
        "business", "fitness", "wellness", "press", "mess", "miss", "kiss",
        "gloss", "floss", "guess", "less", "toss", "doss", "ness", "grass",
        "brass", "class", "glass", "pass", "mass", "ass", "gas",
        "atoll", "albatros", "bilan", "cactus", "cosmos", "détritus", "fils",
        "flirt", "golf", "gym", "mœurs", "plus", "ours", "tennis", "tous",
        "valet", "virus",
    ],
    "t": [
        # Architecture / prompt required
        "sept", "huit", "but", "brut", "chut", "zut", "dot", "net", "cet", "mat",
        "fat", "ouest", "test", "strict", "direct", "correct", "contact",
        "impact", "intact", "compact", "yaourt", "short", "shirt", "sprint",
        "scout", "foot", "toast",
        # Additional common everyday pronounced -t words
        "est", "août", "exact", "inexact", "abrupt", "abstrait", "acharnement",
        "affect", "alcootest", "antitrust", "août", "artefact", "assist", "basket",
        "bat", "best", "bit", "boost", "boycott", "brevet", "brute", "budget",
        "bât", "cact", "cast", "cat", "cent", "chat", "Christ", "chut", "client",
        "cockpit", "collect", "compact", "concept", "concret", "conduct", "connect",
        "constat", "contact", "context", "contest", "contrat", "copyright", "correct",
        "coul", "cricket", "croissant", "deficit", "déficit", "dégoût", "détroit",
        "digest", "direct", "discount", "distinct", "district", "dot", "draft",
        "droit", "duct", "east", "écrit", "effet", "eject", "élect", "exact",
        "exist", "exit", "fact", "fast", "fat", "fiat", "fist", "fit", "flat",
        "flirt", "float", "foot", "forest", "format", "fort", "freak", "fret",
        "fruit", "gadget", "galet", "gant", "gateau", "ghost", "gift", "gilet",
        "granit", "gratuit", "griot", "gust", "habit", "haut", "hit", "hot",
        "huit", "impact", "imput", "incest", "incorrect", "indiscret", "indirect",
        "infect", "intact", "interact", "intérêt", "introvert", "invest", "jacket",
        "jet", "joint", "just", "kart", "kit", "knit", "knot", "kraft", "lacet",
        "lait", "lest", "lift", "light", "limit", "list", "loft", "lost", "lot",
        "luth", "lyft", "mat", "mast", "melt", "mint", "mist", "moot", "mot",
        "nest", "net", "next", "night", "nut", "objet", "offset", "oncle", "opt",
        "ouest", "out", "overdraft", "pack", "pact", "parfait", "part", "past",
        "pat", "perf", "pest", "pet", "pic", "pit", "plot", "point", "pop",
        "port", "post", "pot", "print", "prompt", "prospect", "protest", "put",
        "quad", "quart", "quit", "racket", "raft", "rap", "rat", "react", "red",
        "regret", "rent", "reset", "rest", "right", "riot", "robot", "root",
        "rost", "rot", "rout", "rust", "rut", "saint", "salut", "scent", "scout",
        "script", "sect", "select", "sent", "sept", "set", "shift", "shirt",
        "shoot", "short", "shot", "shut", "sight", "sit", "skate", "skit", "slot",
        "smart", "smut", "soft", "sort", "spot", "sprint", "spurt", "squat",
        "start", "stat", "strict", "stunt", "submit", "subt", "succinct", "suit",
        "sunset", "surf", "suspect", "swat", "sweat", "sweet", "swift", "tact",
        "target", "tart", "tast", "tax", "tect", "tent", "test", "text", "theft",
        "ticket", "tight", "tilt", "toast", "tort", "tot", "tout", "tract",
        "trait", "transit", "trust", "tshirt", "t-shirt", "twist", "unit", "unset",
        "upset", "vast", "verdict", "vest", "volt", "wait", "watt", "west", "wet",
        "whist", "wit", "yacht", "yaourt", "yet", "zénith", "zest", "zut",
        "abject", "absurdit", "accélér", "améthyst", "amput", "août", "artéfact",
        "azimut", "baskett", "bistrot", "boycott", "brut", "but", "cet", "chut",
        "cobalt", "concept", "contact", "correct", "déficit", "diktat", "direct",
        "discret", "district", "dot", "est", "exact", "fat", "fiat", "flirt",
        "foot", "fret", "granit", "huit", "impact", "incorrect", "indirect",
        "infect", "intact", "lest", "lift", "lut", "mat", "net", "ouest", "pact",
        "prurit", "racket", "rut", "scout", "sept", "shirt", "short", "sprint",
        "strict", "subit", "succinct", "tact", "test", "toast", "transit", "trust",
        "verdict", "volt", "watt", "whist", "yacht", "yaourt", "zénith", "zut",
        "nord-est", "sud-est", "nord-ouest", "sud-ouest", "tact", "baskett",
        "compact", "abrupt", "cobalt", "diktat", "granit", "transit", "azimut",
        "prurit", "lut", "fiat", "fret", "lest", "concept", "district", "verdict",
        "infect", "abject", "artéfact", "inexact", "incorrect", "indirect",
        "alcootest", "antitrust", "boycott", "cockpit", "copyright", "discount",
        "digest", "gadget", "jacket", "kart", "kit", "kraft", "loft", "offset",
        "overdraft", "racket", "script", "skate", "slot", "spot", "squat", "sweat",
        "t-shirt", "ticket", "twist", "watt", "volt", "whist", "yacht", "basset",
        "soviets", "transit", "volt", "watt",
    ],
    "d": [
        # Architecture / prompt required
        "sud", "week-end", "stand", "fjord", "raid", "bled", "oued", "lord",
        # Additional verified pronounced -d words
        "baroud", "bermuda", "bid", "blind", "board", "bond", "boyfriend", "brad",
        "brand", "build", "card", "cd", "chad", "child", "cloud", "cold", "cool",
        "dread", "dvd", "ed", "end", "fast-food", "field", "find", "flood",
        "fold", "food", "friend", "fund", "gang", "glad", "gold", "good", "grid",
        "ground", "guard", "hand", "hard", "head", "held", "hold", "hood", "hud",
        "ipad", "ipod", "jihad", "kid", "kind", "land", "lead", "led", "lend",
        "lid", "load", "lord", "loud", "mad", "maid", "mind", "mod", "mood",
        "mud", "need", "nerd", "nord", "odd", "old", "pad", "paid", "pod", "pond",
        "pub", "quad", "quid", "rad", "raid", "rand", "read", "record", "red",
        "rid", "road", "rod", "round", "sad", "said", "sand", "seed", "send",
        "shed", "show", "sid", "skid", "sled", "slid", "sold", "solid", "sound",
        "speed", "squad", "squid", "stand", "stud", "sud", "tab", "tad", "talmud",
        "tand", "tend", "thym", "told", "tread", "trend", "void", "wad", "ward",
        "wed", "weed", "weird", "weld", "wild", "wind", "wood", "word", "yard",
        "yd", "acid", "baroud", "bled", "caïd", "djihad", "fjord", "lord",
        "mahmoud", "oued", "raid", "salut", "stand", "sud", "talmud", "week-end",
        "caïd", "djihad", "fast-food", "jihad", "nerd", "quad", "skinhead",
        "storyboard", "talmud", "trend", "weekend", "wind", "fjord", "stand",
        "baroud", "bled", "oued", "raid", "lord", "sud", "week-end",
    ],
    "x": [
        # Architecture / prompt required (also covered by -ex/-ox/-ax/-yx/-ynx suffixes!)
        "index", "six", "dix",
        # Additional pronounced -x words (many also covered by safe suffixes)
        "apex", "anthrax", "borax", "box", "climax", "codex", "complex", "cortex",
        "duplex", "fax", "fenix", "flex", "fox", "hélix", "index", "inox", "intox",
        "jukebox", "larynx", "latex", "lynx", "max", "mix", "multiplex", "nexus",
        "onyx", "orthodox", "paradox", "pharynx", "phénix", "plex", "prefix",
        "prix", "radix", "réflex", "reflex", "relax", "remix", "rex", "sex",
        "silex", "simplex", "six", "sphinx", "styx", "suffix", "syntax", "tax",
        "telex", "thorax", "triplex", "unisex", "vortex", "wax", "xénon",
    ],
    "z": [
        # Architecture / prompt required
        "gaz", "jazz", "fez", "quartz", "hertz", "blitz", "buzz", "quiz",
        # Additional pronounced -z words
        "ersatz", "fizz", "fuzz", "gaspacho", "gigahertz", "kilohertz", "mégahertz",
        "merguez", "pez", "putsch", "quizz", "raz", "ritz", "schaltz", "schnitz",
        "seltz", "spitz", "spritz", "suez", "topaze", "waltz",
    ],
    "p": [
        # Architecture / prompt required
        "cap", "cep", "clip", "chip", "flop", "gap", "grip", "handicap", "hop",
        "jeep", "ketchup", "lap", "lip", "loop", "map", "pop", "rap", "scoop",
        "slip", "snap", "soap", "soup", "step", "stop", "strip", "swap", "tap",
        "tip", "top", "trap", "trip", "vip", "wrap", "zip",
        # Additional pronounced -p words
        "bip", "bloop", "bump", "camp", "champ", "cheep", "clap", "clop", "coop",
        "cop", "crap", "creep", "crop", "cup", "deep", "dip", "drop", "dump",
        "ep", "flip", "flop", "fop", "gap", "gasp", "grip", "group", "gulp",
        "handicap", "heap", "help", "hip", "hoop", "hop", "hump", "jeep", "julep",
        "jump", "keep", "ketchup", "kip", "lap", "leap", "lip", "loop", "lump",
        "map", "mop", "nap", "nip", "nonstop", "non-stop", "op", "overlap",
        "pep", "pick-up", "pimp", "pip", "plop", "plump", "pop", "prep", "prop",
        "pump", "pup", "ramp", "rap", "reap", "rep", "rip", "romp", "satep",
        "scalp", "scoop", "scrap", "seep", "setup", "set-up", "sharp", "ship",
        "shop", "skip", "slap", "sleep", "slip", "slop", "slump", "snap", "snip",
        "soap", "soup", "spam", "stamp", "start-up", "startup", "steep", "step",
        "stop", "strap", "strip", "strop", "stump", "swap", "sweep", "swoop",
        "tap", "tip", "top", "trap", "trip", "trump", "troupe", "turnip", "up",
        "vamp", "vip", "wasp", "weep", "whip", "whoop", "wrap", "yep", "yup",
        "zip",
    ],
    "g": [
        # Architecture / prompt required (-ing is also a safe suffix rule!)
        "gag", "grog", "blog", "bug", "tag", "gong", "gang", "bang", "smog",
        "rug", "mug", "iceberg", "zigzag",
        # Additional pronounced -g words (non -ing)
        "bag", "big", "bog", "boog", "brig", "chug", "clog", "cog", "crag",
        "diag", "dig", "dog", "drag", "drug", "dug", "egg", "erg", "fig", "flag",
        "flog", "fog", "frog", "gig", "glug", "goulag", "hag", "hog", "hot-dog",
        "hotdog", "hug", "jag", "jig", "jog", "jug", "keg", "lag", "leg", "log",
        "lug", "mag", "meg", "nag", "nog", "nutmeg", "org", "peg", "pig", "ping-pong",
        "plug", "pug", "rag", "rig", "sag", "shag", "slag", "slog", "slug",
        "snag", "snug", "sprig", "stag", "swag", "swig", "thug", "tog", "tug",
        "twig", "vag", "wag", "wig", "zag", "zig", "zig-zag", "zog",
        "bilingue", "feng-shui", "gong", "goulag", "grog", "iceberg", "king-kong",
        "mah-jong", "pang", "ping-pong", "sarong", "smog", "tong", "tuareg",
        "zigzag",
    ],
    "er": [
        # Architecture / prompt required
        "mer", "fer", "ver", "cher", "hier", "fier", "amer", "hiver", "enfer",
        "cancer", "super", "hyper", "cyber", "inter", "laser", "leader",
        "speaker", "revolver", "hamster", "poster", "master", "starter",
        "scooter", "poker", "joker", "bunker", "gangster", "manager", "cuiller",
        "éther", "geyser", "bulldozer",
        # Additional verified pronounced -er words
        "after", "alder", "alter", "aster", "aver", "bacter", "baker", "barber",
        "beaver", "beer", "berber", "best-seller", "bestseller", "biter", "blaster",
        "blender", "blister", "blocker", "boomer", "booster", "border", "boxer",
        "broker", "browser", "buffer", "builder", "burger", "butter", "cahier",
        "camper", "cater", "charter", "cheeseburger", "cher", "cheddar", "cluster",
        "coaster", "cocker", "collider", "computer", "container", "controller",
        "cooler", "copper", "corner", "counter", "cover", "cracker", "crater",
        "cruiser", "cutter", "cyber", "dealer", "decoder", "defender", "designer",
        "diner", "dispatcher", "docker", "dollar", "dossier", "drifter", "driver",
        "dropper", "duster", "éther", "ever", "explorer", "eyeliner", "feeder",
        "fer", "fiber", "fighter", "filler", "filter", "finder", "finger",
        "flower", "flusher", "flutter", "folder", "follower", "footer",
        "former", "freezer", "geyser", "glacier", "glider", "globe-trotter",
        "golfer", "grabber", "grader", "griller", "grinder", "grocer", "grower",
        "gunner", "hacker", "hamburger", "hamster", "handler", "hanger", "header",
        "healer", "heater", "helper", "her", "hier", "hiver", "holder", "hunter",
        "hyper", "imprimer", "inhaler", "insider", "inter", "joker", "jumper",
        "keeper", "killer", "kicker", "killer", "lager", "laser", "layer",
        "leader", "learner", "lever", "lighter", "liner", "listener", "loader",
        "locker", "logger", "loser", "lover", "lumber", "maker", "manager",
        "marker", "master", "matter", "member", "mer", "merger", "messenger",
        "meter", "mixer", "monster", "mother", "mutter", "nager", "never", "niger",
        "number", "offer", "officer", "opener", "order", "other", "outer",
        "outsider", "over", "owner", "packer", "pager", "painter", "partner",
        "passer", "pepper", "per", "peter", "picker", "pillar", "pincer", "pioneer",
        "pitcher", "planner", "player", "plumber", "pointer", "poker",
        "poster", "potter", "pounder", "powder", "power", "prayer", "premier",
        "printer", "producer", "profiler", "provider", "pullover", "pusher",
        "quarter", "quiver", "racer", "radar", "raider", "ranger", "rapper",
        "reader", "reaper", "receiver", "recorder", "register", "remaster",
        "reminder", "render", "reporter", "researcher", "retailer", "revolver",
        "rider", "ringer", "ripper", "river", "roadster", "roaster", "rocker",
        "roller", "rooster", "roster", "router", "rover", "rubber", "runner",
        "sander", "scanner", "scatter", "schooner", "scooter", "scorer", "scraper",
        "screamer", "screener", "sealer", "searcher", "sector", "seller", "sender",
        "server", "setter", "shaker", "shaper", "sheer", "shelter", "shifter",
        "shimmer", "shooter", "shredder", "shutter", "silver", "singer", "sister",
        "skater", "skipper", "slayer", "sleeper", "slider", "smasher", "smoker",
        "sniffer", "sniper", "soccer", "softwarer", "solver", "spanker", "speaker",
        "speeder", "spider", "spinner", "spoiler", "sprayer", "sprinter", "squatter",
        "stacker", "stager", "stammer", "starter", "steamer", "steeler", "sticker",
        "stinger", "stocker", "stopper", "stranger", "streamer", "striker",
        "stripper", "stroller", "studier", "stuffer", "summer", "super", "supper",
        "surfer", "sweeper", "swimmer", "swinger", "switcher",
        "taker", "tamer", "taner", "tanker", "tapper", "teacher", "teaser",
        "tender", "tester", "thriller", "ticker", "tiler", "timber", "timer",
        "toaster", "toddler", "toner", "topper", "tower", "tracer", "tracker",
        "trader", "trailer", "trainer", "trapper", "traveler", "trigger", "trimmer",
        "trooper", "trotter", "trucker", "tumbler", "tuner", "tupper", "turner",
        "twister", "twitter", "ulster", "under", "upper", "user", "usher",
        "ver", "viewer", "viper", "walker", "washer", "water", "weaver", "weber",
        "weller", "westerner", "whimper", "whisper", "wielder", "wiper", "wonder",
        "worker", "wrapper", "writer", "zipper",
        "amer", "bunker", "cancer", "cher", "cuiller", "cyber", "enfer", "éther",
        "fer", "fier", "gangster", "geyser", "hamster", "hier", "hiver", "hyper",
        "inter", "joker", "laser", "leader", "manager", "master", "mer", "poker",
        "poster", "revolver", "scooter", "speaker", "starter", "super", "ver",
        "bulldozer", "best-seller", "charter", "corner", "dealer",
        "hamburger", "imposteur", "outlaw", "pull-over", "pullover", "reporter",
        "scanner", "shampooer", "spoiler", "thriller", "tuner",
        "western", "alter ego", "aster", "détecteur", "éther", "foster", "magister",
        "pater", "polyester", "sphincter", "trochanter", "ulster", "weber",
        "before", "bestseller", "charter", "cluster", "container", "corner",
        "cocker", "cutter", "dealer", "designer", "dossier", "éther",
        "follower", "freezer", "gangster", "geyser", "golfer", "hacker", "hamburger",
        "hamster", "header", "hunter", "imprimer", "insider", "inter", "joker",
        "kicker", "killer", "laser", "leader", "liner", "loser", "lover", "maker",
        "manager", "marker", "master", "mer", "monster", "outsider", "partner",
        "pater", "player", "poker", "polyester", "poster", "pullover", "quaker",
        "ranger", "rapper", "reader", "reporter", "revolver", "rider", "rocker",
        "roller", "router", "runner", "scanner", "scooter", "seller", "server",
        "shaker", "shooter", "sniper", "speaker", "sphincter", "spoiler", "sprinter",
        "starter", "sticker", "stranger", "streamer", "striker", "super",
        "surfer", "swinger", "teacher", "teaser", "thriller", "ticker", "timer",
        "toaster", "toner", "tracker", "trader", "trailer", "trainer", "trigger",
        "tuner", "twister", "ulster", "user", "ver", "viewer", "washer", "weber",
        "westerner", "wonder", "worker", "writer", "zipper",
        # Explicitly also keep French words with pronounced -er from prompt:
        "bulldozer", "cuiller", "amer", "cher", "enfer", "fer", "fier", "hier",
        "hiver", "mer", "ver", "cancer", "super", "hyper", "cyber", "inter",
        "laser", "leader", "speaker", "revolver", "hamster", "poster", "master",
        "starter", "scooter", "poker", "joker", "bunker", "gangster", "manager",
        "éther", "geyser", "aster", "cahier", "dîner", "donner", "parler",
        "polyester", "sphincter", "pater", "magister", "revolver", "weber",
        "ulster",
    ],
    "e": [
        # Monosyllabic French schwa words — NEVER fade final e!
        "je", "me", "te", "se", "le", "de", "ne", "ce", "que",
        # Also rare pronounced final -e loanwords (keep compact)
        "ke", "re", "be", "fe", "ge", "he", "pe", "ve", "we", "xe", "ye", "ze",
    ],
    "es": [
        # Monosyllabic /e/ -es words — keep 'e' pronounced, only fade 's'!
        "les", "des", "mes", "tes", "ses", "ces", "es",
    ],
}

# Explicit architecture/prompt required words per category (always kept even if missing from one raw source)
REQUIRED_PRONOUNCED: dict[str, set[str]] = {
    "s": {
        "fils", "ours", "bus", "virus", "bonus", "campus", "cactus", "tennis",
        "maïs", "oasis", "mars", "hélas", "atlas", "sens", "vis", "lis", "mœurs",
        "jadis", "gratis", "bis", "iris", "ibis", "métis", "cassis", "tournevis",
        "stress", "express", "processus", "consensus", "cosmos", "albatros",
        "rhinocéros", "plus", "tous", "os",
        "moeurs", "blues", "pesos", "gus",
    },
    "t": {
        "sept", "huit", "but", "brut", "chut", "zut", "dot", "net", "cet", "mat",
        "fat", "ouest", "test", "strict", "direct", "correct", "contact",
        "impact", "intact", "compact", "yaourt", "short", "shirt", "sprint",
        "scout", "foot", "toast", "exact", "août",
        "appart",
    },
    "d": {"sud", "week-end", "stand", "fjord", "raid", "bled", "oued", "lord", "kid"},
    "x": {"index", "six", "dix"},
    "z": {"gaz", "jazz", "fez", "quartz", "hertz", "blitz", "buzz", "quiz"},
    "p": {
        "cap", "cep", "clip", "chip", "flop", "gap", "grip", "handicap", "hop",
        "jeep", "ketchup", "lap", "lip", "loop", "map", "pop", "rap", "scoop",
        "slip", "snap", "soap", "soup", "step", "stop", "strip", "swap", "tap",
        "tip", "top", "trap", "trip", "vip", "wrap", "zip",
    },
    "g": {
        "gag", "grog", "blog", "bug", "tag", "gong", "gang", "bang", "smog",
        "rug", "mug", "iceberg", "zigzag",
    },
    "er": {
        "mer", "fer", "ver", "cher", "hier", "fier", "amer", "hiver", "enfer",
        "cancer", "super", "hyper", "cyber", "inter", "laser", "leader",
        "speaker", "revolver", "hamster", "poster", "master", "starter",
        "scooter", "poker", "joker", "bunker", "gangster", "manager", "cuiller",
        "éther", "geyser", "bulldozer",
        "ter", "drifter", "führer",
    },
    "e": {"je", "me", "te", "se", "le", "de", "ne", "ce", "que", "mme", "mlle", "re"},
    "es": {"les", "des", "mes", "tes", "ses", "ces", "es"},
}

# Suffix checkers for pronounced finals
PRON_CHECKERS: dict[str, Callable[[str], bool]] = {
    "s": lambda p: p.endswith("s"),
    "t": lambda p: p.endswith("t"),
    "d": lambda p: p.endswith("d"),
    "x": lambda p: p.endswith(("ks", "gz", "s", "z")),
    "z": lambda p: p.endswith(("z", "s", "ts")),
    "p": lambda p: p.endswith("p"),
    "g": lambda p: p.endswith(("g", "ɡ", "ŋ")),
    "er": lambda p: p.endswith("ʁ"),
    "e": lambda p: True,
    "es": lambda p: True,
}

# Safe high-precision suffixes verified across full ipa-dict
PRONOUNCED_SUFFIX_DEFS = [
    ("ex", "x", lambda p: p.endswith(("ks", "gz", "s", "z"))),
    ("ox", "x", lambda p: p.endswith(("ks", "gz", "s", "z"))),
    ("ax", "x", lambda p: p.endswith(("ks", "gz", "s", "z"))),
    ("yx", "x", lambda p: p.endswith(("ks", "gz", "s", "z"))),
    ("ynx", "x", lambda p: p.endswith(("ks", "gz", "s", "z"))),
    ("ing", "g", lambda p: p.endswith(("ŋ", "ɡ", "g"))),
]

# Cap per category to keep total compact (~300-600 high-value words across all 10 categories)
CATEGORY_CAPS = {
    "s": 104,
    "t": 96,
    "d": 36,
    "x": 20,
    "z": 25,
    "p": 55,
    "g": 35,
    "er": 88,
    "e": 12,
    "es": 7,
}


def build_pronounced_finals(ipa: dict[str, list[str]], rd: dict[str, list]) -> dict:
    # 1. Verify safe suffixes against FULL ipa-dict + readapt
    safe_suffixes: dict[str, dict] = {}
    for suf, letter, check_fn in PRONOUNCED_SUFFIX_DEFS:
        ipa_words = [w for w in sorted(ipa) if w.endswith(suf) and ALPHA_RE.match(w) and len(w) > len(suf)]
        pronounced = []
        exceptions = []
        for w in ipa_words:
            if all(check_fn(p) for p in ipa[w]):
                pronounced.append(w)
            else:
                exceptions.append(w)
        # Check readapt-only words too (ignore known readapt typo 'lobbying')
        rd_only_exc = []
        for w, entry in rd.items():
            if w == "lobbying":
                continue
            if w.endswith(suf) and w not in ipa and ALPHA_RE.match(w) and len(w) > len(suf):
                sil = readapt_silent_indices(entry)
                if (len(w) - 1) in sil:
                    rd_only_exc.append(w)
        all_exc = sorted(set(exceptions) | set(rd_only_exc))
        # Also note plurals of exceptions for -ing (e.g. poings, coings)
        safe_suffixes[f"-{suf}"] = {
            "letter": letter,
            "exceptions": all_exc,
            "ipa_total": len(ipa_words),
            "ipa_pronounced": len(pronounced),
            "precision_pct": round(100.0 * len(pronounced) / len(ipa_words), 2) if ipa_words else 100.0,
        }

    # Also verify -ct and -cts (NOT a safe suffix because respect/aspect/instinct/distinct/succinct are silent!)
    ct_pron = ct_sil = ct_amb = 0
    ct_sil_words = []
    for w in sorted(set(rd) & set(ipa)):
        if w.endswith("ct") and ALPHA_RE.match(w):
            flags = [p.endswith("t") for p in ipa[w]]
            if all(flags):
                ct_pron += 1
            elif not any(flags):
                ct_sil += 1
                ct_sil_words.append(w)
            else:
                ct_amb += 1

    # 2. Build verified compact word lists per category
    words_out: dict[str, list[str]] = {}
    ambiguous_protected: dict[str, dict] = {}
    rejected_log: list[dict] = []

    for cat in ["s", "t", "d", "x", "z", "p", "g", "er", "e", "es"]:
        req = REQUIRED_PRONOUNCED[cat]
        check_fn = PRON_CHECKERS[cat]

        # Start with required words
        selected: set[str] = set(req)
        # Collect additional verified words present in BOTH rd and ipa (not covered by safe_suffixes!)
        extra_both: list[str] = []
        extra_ipa_only: list[str] = []
        candidates = sorted(set(PRONOUNCED_CURATED[cat]) - req)

        for w in candidates:
            if w in selected:
                continue
            if cat == "er" and (not w.endswith("er") or w.endswith(("ier", "ger"))):
                # Only keep genuine pronounced -er words (never -ier like cahier/premier/dossier, never -ger like nager)
                if w != "manager":
                    continue
            if cat != "er" and cat != "e" and cat != "es" and not w.endswith(cat):
                continue
            if cat == "e" or cat == "es":
                continue  # keep e & es strictly to monosyllabic French set
            # Skip words already covered by safe_suffixes (unless in required list)
            if cat == "x" and w.endswith(("ex", "ox", "ax", "yx", "ynx")):
                continue
            if cat == "g" and w.endswith("ing"):
                continue

            if w in ipa:
                flags = [check_fn(p) for p in ipa[w]]
                if not any(flags):
                    rejected_log.append({"cat": cat, "word": w, "reason": "silent_in_ipa", "ipa": ipa[w]})
                    continue
                if not all(flags):
                    ambiguous_protected[w] = {"category": cat, "ipa": ipa[w], "decision": "protect_final"}
                if w in rd:
                    # Verify readapt doesn't contradict on unambiguous words
                    sil = readapt_silent_indices(rd[w])
                    if (len(w) - 1) in sil and all(flags):
                        # Known dataset disagreement (e.g. cassis)
                        extra_both.append(w)
                    elif (len(w) - 1) not in sil:
                        extra_both.append(w)
                else:
                    extra_ipa_only.append(w)

        cap = CATEGORY_CAPS[cat]
        # Prefer words in both datasets first, shorter/common words first
        extra_both.sort(key=lambda w: (len(w), w))
        for w in extra_both:
            if len(selected) >= cap:
                break
            selected.add(w)

        # Verify every required word & flag ambiguous ones
        for w in sorted(req):
            if w in ipa and cat not in ("e", "es"):
                flags = [check_fn(p) for p in ipa[w]]
                if not all(flags) and any(flags):
                    ambiguous_protected[w] = {"category": cat, "ipa": ipa[w], "decision": "protect_final"}
                elif not any(flags):
                    # Flag genuine mismatch (e.g. 'est' excluded from req, 'août' is ambiguous)
                    rejected_log.append({"cat": cat, "word": w, "reason": "kept_required_check_ipa", "ipa": ipa[w]})

        words_out[cat] = sorted(selected)

    # Verify -nc exceptions (pronounced c after n)
    nc_exceptions = []
    for w in ["donc", "zinc", "avec"]:
        if w in ipa:
            nc_exceptions.append({"word": w, "ipa": ipa[w]})

    total_words = sum(len(v) for v in words_out.values())
    return {
        "description": "High-value French words whose final letter (or monosyllabic e/es) is pronounced or genuinely ambiguous and must be protected from fading.",
        "safe_suffixes": safe_suffixes,
        "words": words_out,
        "nc_exceptions": ["donc", "zinc"],
        "ambiguous_protected": dict(sorted(ambiguous_protected.items())),
        "analysis": {
            "ct_not_safe_suffix": {
                "overlap_pronounced": ct_pron,
                "overlap_silent": ct_sil,
                "overlap_ambiguous": ct_amb,
                "silent_examples": ct_sil_words,
                "note": "'-ct' is NOT a safe suffix because respect/aspect/instinct/distinct/succinct/suspect/circonspect have silent ct; pronounced -ct words are listed explicitly under 't'.",
            },
            "nc_exceptions_verified": nc_exceptions,
        },
        "stats": {
            "total_words": total_words,
            "per_category": {k: len(v) for k, v in words_out.items()},
            "safe_suffix_count": len(safe_suffixes),
            "ambiguous_count": len(ambiguous_protected),
            "curated_rejected_as_silent": len([r for r in rejected_log if r["reason"] == "silent_in_ipa"]),
        },
    }


# ---------------------------------------------------------------------------
# 3. Internal & non-default-final silent letters (force_silent.json)
# ---------------------------------------------------------------------------

# Each entry: (word, silent_indices_0based, category, note)
FORCE_SILENT_WORDS: list[tuple[str, list[int], str, str]] = [
    # Internal p
    ("sept", [2], "internal_p", "p silent; t pronounced (/sɛt/)"),
    ("septième", [2, 7], "internal_p", "p and final e silent (/sɛtjɛm/)"),
    ("septièmes", [2, 7, 8], "internal_p", "p, e, and s silent (/sɛtjɛm/)"),
    ("temps", [3, 4], "internal_p", "p and s silent (/tɑ̃/)"),
    ("printemps", [7, 8], "internal_p", "p and s silent (/pʁɛ̃tɑ̃/)"),
    ("longtemps", [3, 7, 8], "internal_p", "g, p, s silent (/lɔ̃tɑ̃/)"),
    ("corps", [3, 4], "internal_p", "p and s silent (/kɔʁ/)"),
    ("prompt", [4, 5], "internal_p", "p and t silent (/pʁɔ̃/)"),
    ("prompts", [4, 5, 6], "internal_p", "p, t, s silent (/pʁɔ̃/)"),
    ("automne", [4, 6], "internal_m", "m and final e silent (/otɔn/)"),
    # Internal g
    ("doigt", [3, 4], "internal_g", "g and t silent (/dwa/)"),
    ("doigts", [3, 4, 5], "internal_g", "g, t, s silent (/dwa/)"),
    ("vingt", [3, 4], "internal_g", "standalone: g and t silent (/vɛ̃/); in vingt-deux..neuf / vingt-et-un keep t"),
    ("vingts", [3, 4, 5], "internal_g", "g, t, s silent (/vɛ̃/)"),
    # Final/pre-s c
    ("blanc", [4], "final_c", "c silent (/blɑ̃/)"),
    ("blancs", [4, 5], "final_c", "c, s silent (/blɑ̃/)"),
    ("franc", [4], "final_c", "c silent (/fʁɑ̃/)"),
    ("francs", [4, 5], "final_c", "c, s silent (/fʁɑ̃/)"),
    ("banc", [3], "final_c", "c silent (/bɑ̃/)"),
    ("bancs", [3, 4], "final_c", "c, s silent (/bɑ̃/)"),
    ("tronc", [4], "final_c", "c silent (/tʁɔ̃/)"),
    ("troncs", [4, 5], "final_c", "c, s silent (/tʁɔ̃/)"),
    ("jonc", [3], "final_c", "c silent (/ʒɔ̃/)"),
    ("joncs", [3, 4], "final_c", "c, s silent (/ʒɔ̃/)"),
    ("flanc", [4], "final_c", "c silent (/flɑ̃/)"),
    ("flancs", [4, 5], "final_c", "c, s silent (/flɑ̃/)"),
    ("tabac", [4], "final_c", "c silent (/taba/)"),
    ("tabacs", [4, 5], "final_c", "c, s silent (/taba/)"),
    ("estomac", [6], "final_c", "c silent (/ɛstɔma/)"),
    ("estomacs", [6, 7], "final_c", "c, s silent (/ɛstɔma/)"),
    ("croc", [3], "final_c", "c silent (/kʁo/)"),
    ("crocs", [3, 4], "final_c", "c, s silent (/kʁo/)"),
    ("accroc", [5], "final_c", "c silent (/akʁo/)"),
    ("accrocs", [5, 6], "final_c", "c, s silent (/akʁo/)"),
    ("escroc", [5], "final_c", "c silent (/ɛskʁo/)"),
    ("escrocs", [5, 6], "final_c", "c, s silent (/ɛskʁo/)"),
    ("porc", [3], "final_c", "c silent (/pɔʁ/)"),
    ("porcs", [3, 4], "final_c", "c, s silent (/pɔʁ/)"),
    ("clerc", [4], "final_c", "c silent (/klɛʁ/)"),
    ("clercs", [4, 5], "final_c", "c, s silent (/klɛʁ/)"),
    ("caoutchouc", [9], "final_c", "c silent (/kautʃu/)"),
    ("caoutchoucs", [9, 10], "final_c", "c, s silent (/kautʃu/)"),
    ("respect", [5, 6], "final_c", "c, t silent (/ʁɛspɛ/)"),
    ("respects", [5, 6, 7], "final_c", "c, t, s silent (/ʁɛspɛ/)"),
    ("aspect", [4, 5], "final_c", "c, t silent (/aspɛ/)"),
    ("aspects", [4, 5, 6], "final_c", "c, t, s silent (/aspɛ/)"),
    ("instinct", [6, 7], "final_c", "c, t silent (/ɛ̃stɛ̃/)"),
    ("instincts", [6, 7, 8], "final_c", "c, t, s silent (/ɛ̃stɛ̃/)"),
    ("distinct", [6, 7], "final_c", "c, t silent (/distɛ̃/)"),
    ("distincts", [6, 7, 8], "final_c", "c, t, s silent (/distɛ̃/)"),
    ("succinct", [6, 7], "final_c", "c, t silent (/syksɛ̃/)"),
    ("succincts", [6, 7, 8], "final_c", "c, t, s silent (/syksɛ̃/)"),
    # f
    ("clef", [3], "final_f", "f silent (/kle/)"),
    ("clefs", [3, 4], "final_f", "f, s silent (/kle/)"),
    ("œufs", [2, 3], "final_f", "standard plural /ø/; singular œuf keeps f"),
    ("bœufs", [3, 4], "final_f", "standard plural /bø/; singular bœuf keeps f"),
    ("oeufs", [3, 4], "final_f", "ASCII oe variant of œufs; standard plural /ø/"),
    ("boeufs", [4, 5], "final_f", "ASCII oe variant of bœufs; standard plural /bø/"),
    ("nerf", [3], "final_f", "f silent in ipa-dict & readapt (/nɛʁ/)"),
    ("nerfs", [3, 4], "final_f", "f, s silent (/nɛʁ/)"),
    # l
    ("fils", [2], "internal_l", "l silent, s pronounced (/fis/)"),
    ("outil", [4], "final_l", "l silent (/uti/)"),
    ("outils", [4, 5], "final_l", "l, s silent (/uti/)"),
    ("fusil", [4], "final_l", "l silent (/fyzi/)"),
    ("fusils", [4, 5], "final_l", "l, s silent (/fyzi/)"),
    ("gentil", [5], "final_l", "l silent (/ʒɑ̃ti/)"),
    ("gentils", [5, 6], "final_l", "l, s silent (/ʒɑ̃ti/)"),
    ("persil", [5], "final_l", "l silent (/pɛʁsi/)"),
    ("sourcil", [6], "final_l", "l silent (/suʁsi/)"),
    ("sourcils", [6, 7], "final_l", "l, s silent (/suʁsi/)"),
    ("nombril", [6], "final_l", "traditional silent l (ipa-dict lists /il/)"),
    ("nombrils", [6, 7], "final_l", "traditional silent l, s (ipa-dict lists /il/)"),
    ("baril", [4], "final_l", "traditional silent l (ipa-dict lists /il/)"),
    ("barils", [4, 5], "final_l", "traditional silent l, s (ipa-dict lists /il/)"),
    ("chenil", [5], "final_l", "traditional silent l (ipa-dict lists /il/)"),
    ("chenils", [5, 6], "final_l", "traditional silent l, s (ipa-dict lists /il/)"),
    ("fournil", [6], "final_l", "traditional silent l (ipa-dict lists /il/)"),
    ("fournils", [6, 7], "final_l", "traditional silent l, s (ipa-dict lists /il/)"),
    ("pouls", [3, 4], "final_l", "l, s silent (/pu/)"),
    ("cul", [2], "final_l", "l silent (/ky/)"),
    ("culs", [2, 3], "final_l", "l, s silent (/ky/)"),
    ("saoul", [1, 4], "final_l", "a, l silent (/su/)"),
    ("saouls", [1, 4, 5], "final_l", "a, l, s silent (/su/)"),
    ("soûl", [3], "final_l", "l silent (/su/)"),
    ("soûls", [3, 4], "final_l", "l, s silent (/su/)"),
    # b
    ("plomb", [4], "final_b", "b silent (/plɔ̃/)"),
    ("plombs", [4, 5], "final_b", "b, s silent (/plɔ̃/)"),
    ("aplomb", [5], "final_b", "b silent (/aplɔ̃/)"),
    # r
    ("monsieur", [7], "final_r", "r silent (/məsjø/)"),
    ("messieurs", [7, 8], "final_r", "r, s silent (/mesjø/)"),
    ("gars", [2, 3], "final_r", "r, s silent (/ga/)"),
    # s (internal + verb est)
    ("est", [1, 2], "internal_s", "verb default /ɛ/; Stage 1 protects l'est/d'est/nord-est/sud-est"),
    ("lesquels", [2, 7], "internal_s", "internal s and final s silent (/lekɛl/)"),
    ("desquels", [2, 7], "internal_s", "internal s and final s silent (/dekɛl/)"),
    ("lesquelles", [2, 8, 9], "internal_s", "internal s and final es silent (/lekɛl/)"),
    ("desquelles", [2, 8, 9], "internal_s", "internal s and final es silent (/dekɛl/)"),
    # Silent vowels
    ("oignon", [1], "silent_vowel", "i silent (/ɔɲɔ̃/)"),
    ("oignons", [1, 6], "silent_vowel", "i and s silent (/ɔɲɔ̃/)"),
    ("août", [0], "silent_vowel", "a silent (/u/ or /ut/; t protected as ambiguous)"),
    ("paon", [1], "silent_vowel", "a silent (/pɑ̃/)"),
    ("paons", [1, 4], "silent_vowel", "a, s silent (/pɑ̃/)"),
    ("faon", [1], "silent_vowel", "a silent (/fɑ̃/)"),
    ("faons", [1, 4], "silent_vowel", "a, s silent (/fɑ̃/)"),
    ("taon", [1], "silent_vowel", "a silent (/tɑ̃/)"),
    ("taons", [1, 4], "silent_vowel", "a, s silent (/tɑ̃/)"),
    ("paiement", [3], "silent_vowel", "e silent (/pɛmɑ̃/)"),
    ("paiements", [3, 8], "silent_vowel", "internal e and final s silent (/pɛmɑ̃/)"),
    ("remerciement", [7], "silent_vowel", "e silent (/ʁəmɛʁsimɑ̃/)"),
    ("remerciements", [7, 12], "silent_vowel", "internal e and final s silent (/ʁəmɛʁsimɑ̃/)"),
    ("dévouement", [5], "silent_vowel", "e silent (/devumɑ̃/)"),
    ("dévouements", [5, 10], "silent_vowel", "internal e and final s silent (/devumɑ̃/)"),
    ("gaiement", [3], "silent_vowel", "e silent (/gemɑ̃/)"),
]

# Productive internal silent-letter stems (exact prefix + offset inside prefix)
FORCE_SILENT_STEMS: list[dict] = [
    {"stem": "compt", "silent_offsets": [3], "category": "internal_p", "examples": ["compte", "compter", "comptes", "compteur", "comptable"]},
    {"stem": "bapt", "silent_offsets": [2], "category": "internal_p", "examples": ["baptême", "baptiser", "baptiste", "baptismal"]},
    {"stem": "sculpt", "silent_offsets": [4], "category": "internal_p", "examples": ["sculpter", "sculpture", "sculpteur", "sculpté"]},
    {"stem": "dompt", "silent_offsets": [3], "category": "internal_p", "examples": ["dompter", "dompteur", "dompté"]},
    {"stem": "exempt", "silent_offsets": [4], "category": "internal_p", "examples": ["exempt", "exempter", "exempté"]},
    {"stem": "prompt", "silent_offsets": [4], "category": "internal_p", "examples": ["prompt", "promptement", "promptitude"]},
    {"stem": "condamn", "silent_offsets": [5], "category": "internal_m", "examples": ["condamner", "condamné", "condamnation"]},
    {"stem": "damn", "silent_offsets": [2], "category": "internal_m", "examples": ["damner", "damné", "damnation"]},
    {"stem": "doigt", "silent_offsets": [3], "category": "internal_g", "examples": ["doigt", "doigts", "doigter", "doigté"]},
    {"stem": "vingt", "silent_offsets": [3], "category": "internal_g", "examples": ["vingt", "vingts", "vingtaine", "vingtaines", "vingtième", "vingtièmes", "vingt-deux", "vingt-trois", "vingt-et-un"], "note": "Fade 'g' in vingt and all vingt* derivatives/compounds; keep 't' in hyphenated compounds (vingt-et-un..vingt-neuf) via Stage 1."},
]


def build_force_silent(ipa: dict[str, list[str]], rd: dict[str, list]) -> dict:
    words_dict: dict[str, dict] = {}
    discrepancies: list[dict] = []

    for word, indices, category, note in FORCE_SILENT_WORDS:
        # Sanity check indices are sorted, unique, and in-bounds
        assert all(0 <= i < len(word) for i in indices), f"Bad index in {word}: {indices}"
        assert indices == sorted(set(indices)), f"Unsorted/dup index in {word}: {indices}"

        letters = [word[i] for i in indices]
        rd_sil = readapt_silent_indices(rd[word]) if word in rd else None
        ipa_prons = ipa.get(word)

        status = "verified"
        if rd_sil is not None and not set(indices).issubset(set(rd_sil)):
            # Check why: e.g. oignon/paon/faon/taon keep digraph in readapt, nombril/baril/chenil/dompter differ
            status = "curated_override"
            discrepancies.append({
                "word": word,
                "force_silent": indices,
                "readapt_silent": rd_sil,
                "ipa": ipa_prons,
                "note": note,
            })
        elif rd_sil is None and ipa_prons is None:
            status = "missing_both"
            discrepancies.append({"word": word, "force_silent": indices, "readapt_silent": None, "ipa": None, "note": note})
        elif rd_sil is None:
            status = "verified_ipa_only"

        words_dict[word] = {
            "silent_indices": indices,
            "silent_letters": letters,
            "category": category,
            "status": status,
        }

    # Verify échecs explicitly (prompt mentioned échecs under c, but ipa-dict & readapt pronounce c!)
    echecs_note = {
        "word": "échecs",
        "ipa": ipa.get("échecs"),
        "readapt_silent": readapt_silent_indices(rd["échecs"]) if "échecs" in rd else None,
        "decision": "NOT in force_silent for 'c': in modern standard French (both ipa-dict /eʃɛk/ and readapt sil=[5]), 'c' is pronounced /k/ and only final 's' is silent (handled by general_silent).",
    }

    return {
        "description": "Verified French words and stems with internal or non-default-final silent letters.",
        "stems": FORCE_SILENT_STEMS,
        "words": words_dict,
        "contextual_rules": {
            "est": {
                "default_silent_indices": [1, 2],
                "protect_after": ["l'", "l’", "d'", "d’", "nord-", "sud-"],
                "note": "Verb 'est' (/ɛ/) fades s and t; compass noun 'Est' (/ɛst/) is protected in Stage 1.",
            },
            "vingt": {
                "standalone_silent_indices": [3, 4],
                "plural_vingts_silent_indices": [3, 4, 5],
                "hyphenated_prefix_silent_indices": [3],
                "note": "'vingt' and 'vingts' fade g and t; 'vingt-' compounds (vingt-deux..vingt-neuf, vingt-et-un) fade only g and keep t pronounced.",
            },
        },
        "discrepancies": discrepancies,
        "audited_exclusions": [echecs_note],
        "stats": {
            "word_count": len(words_dict),
            "stem_count": len(FORCE_SILENT_STEMS),
            "discrepancy_count": len(discrepancies),
        },
    }


# ---------------------------------------------------------------------------
# 4. 3rd-person plural -ent verbs, safe suffixes, and homographs
# ---------------------------------------------------------------------------

def ent_is_silent_readapt(entry: list) -> bool:
    ph = entry[0]
    return len(ph) >= 3 and ph[-3:] == [0, 0, 0]


def ent_is_silent_ipa_for_suffix(suf: str, pron: str) -> bool:
    """Accurate IPA check for -ent silence without false positives on stem -an/-en + t + ent.

    For suffixes like -aient, -èrent, -irent, -urent, -oient, -ssent, -llent,
    -nnent, -ppent, -ffent, -gnent, -chent, -sent, -rent, -vent, -nent, -pent,
    -quent, -guent, -bent, -fent, -ouent, -éent, -uient:
    a pronounced -ent ending ends with a nasal vowel (/ɑ̃/, /ɛ̃/, /ɔ̃/, /œ̃/) or /ɑ̃t/.
    """
    return not pron.endswith(("ɑ̃", "ɑ̃t", "ɛ̃", "ɛ̃t", "ɔ̃", "œ̃"))


# Candidate suffixes ordered from highest structural certainty to broader ones
ENT_CANDIDATE_SUFFIXES = [
    "aient", "èrent", "irent", "urent", "îrent", "ûrent", "oient", "yent",
    "uient", "éent", "ouent",
    "nnent", "gnent", "ppent", "ffent", "bbent", "ggent",
    "chent", "phent", "shent", "zent", "bent", "fent",
    "ssent", "llent", "ttent", "guent",
    "sent", "rent", "pent", "quent", "nent", "vent",
]

# Known French proper nouns / rare words absent from ipa-dict that end in safe suffixes
EXTRA_PROPER_NOUN_EXCEPTIONS: dict[str, list[str]] = {
    "rent": ["laurent", "florent", "brent", "trent", "saint-laurent"],
    "vent": ["event", "évent", "contrevent", "convent", "abrivent"],
    "sent": ["dissent", "assent"],
    "lent": ["covalent"],
    "chent": ["pschent"],
}

EXPLICIT_ENT_VERBS = [
    "parlent", "mangent", "aiment", "disent", "savent", "peuvent", "veulent",
    "doivent", "voient", "croient", "écrivent", "lisent", "jouent",
    "travaillent", "dorment", "partent", "sortent", "vivent", "suivent",
    "courent", "ouvrent", "offrent", "souffrent", "couvrent", "meurent",
    "donnent", "trouvent", "pensent", "regardent", "écoutent", "restent",
    "passent", "arrivent", "entrent", "montent", "tombent", "demandent",
    "répondent", "attendent", "entendent", "vendent", "rendent", "perdent",
    "prennent", "viennent", "tiennent", "mettent", "battent", "soient",
    "aient", "fassent", "puissent", "sachent", "veuillent", "aillent",
    "marchent", "cherchent", "portent", "habitent", "chantent", "dansent",
    "changent", "bougent", "nagent", "voyagent", "partagent", "protègent",
    "dirigent", "exigent", "corrigent", "rédigent", "obligent",
    "boivent", "servent", "finissent", "choisissent", "réussissent",
    "connaissent", "paraissent", "laissent", "comprennent", "apprennent",
    "reçoivent", "rêvent", "lèvent", "achètent", "appellent", "jettent",
    "payent", "essaient", "envoient", "voient", "croient", "rient", "fuient",
    "crée", "créent", "continuent", "situent", "tuent", "saluent", "évaluent",
    "décident", "aident", "gardent", "bordent", "abordent", "accordent",
    "invitent", "évitent", "visitent", "profitent", "méritent", "quittent",
    "notent", "votent", "montrent", "rencontrent", "rentrent", "préparent",
    "répètent", "complètent", "reflètent", "arrêtent", "prêtent", "fêtent",
    "tentent", "mentent", "sentent", "chantent", "plantent", "racontent",
    "remontent", "comptent", "apportent", "emportent", "supportent",
    "rapportent", "comportent", "transportent", "sortent", "importent",
    "exportent", "jettent", "rejettent", "projettent", "promettent",
    "permettent", "admettent", "remettent", "soumettent", "commettent",
    "transmettent", "défendent", "étendent", "prétendent", "suspendent",
    "descendent", "confondent", "fondent", "correspondent", "débordent",
    "mordent", "tordent", "perdent", "reçoivent", "aperçoivent", "conçoivent",
    "déçoivent", "doivent", "pleuvent", "meuvent", "émeuvent", "prouvent",
    "approuvent", "trouvent", "retrouvent", "éprouvent", "poussent",
    "passent", "dépassent", "cassent", "chassent", "ramassent", "amassent",
    "embrassent", "placent", "remplacent", "avancent", "lancent", "annoncent",
    "prononcent", "renoncent", "dénoncent", "commencent", "recommencent",
    "influencent", "dansent", "pensent", "dépensent", "compensent",
    "récompensent", "dispensent", "offensent", "recensent",
    "ferment",  # Note: also listed in homographs? Check ipa-dict!
    # Verified unambiguous common 3pl -ent verbs (0 noun/adj homographs)
    "semblent", "ressemblent", "tremblent", "rassemblent", "assemblent",
    "existent", "insistent", "résistent", "persistent", "assistent",
    "subsistent", "consistent", "valent", "volent", "forment", "transforment",
    "informent", "calment", "filment", "fument", "allument", "assument",
    "résument", "consomment", "nomment", "sèment", "estiment", "expriment",
    "impriment", "suppriment", "animent", "crient", "rient", "prient",
    "trient", "lient", "plient", "oublient", "étudient", "remercient",
    "marient", "varient", "foutent", "écoutent", "goûtent", "ajoutent",
    "doutent", "coûtent", "redoutent",
]

# Never-fade 3pl/common short words where -ent is not present (sanity guardrail)
EXCLUDED_NON_ENT = ["font", "sont", "ont", "vont"]

# True French -ent homographs (noun/adj vs 3pl verb — fade 'ent' ONLY after ils/elles, else fade only 't')
ENT_HOMOGRAPHS = [
    "président",
    "content",
    "parent",
    "couvent",
    "excellent",
    "violent",
    "résident",
    "différent",
    "précédent",
    "affluent",
    "convergent",
    "divergent",
    "négligent",
    "expédient",
    "équivalent",
    "influent",
    "incident",
    "absent",
    "présent",
    "ferment",
    "confluent",
    "somnolent",
    "dément",
    "accent",
    "agent",
]

# Narrow the homograph set strictly to genuine French noun/adj vs verb-3pl pairs
ENT_HOMOGRAPHS_CLEAN = [
    "président",
    "content",
    "parent",
    "couvent",
    "excellent",
    "violent",
    "résident",
    "différent",
    "précédent",
    "affluent",
    "convergent",
    "divergent",
    "négligent",
    "expédient",
    "équivalent",
    "influent",
    "incident",
    "absent",
    "présent",
    "ferment",
    "confluent",
]


def build_ent_verbs(ipa: dict[str, list[str]], rd: dict[str, list]) -> dict:
    # Full suffix precision audit across ALL 244k ipa-dict entries + readapt-only entries
    all_ent_ipa = [w for w in sorted(ipa) if w.endswith("ent") and ALPHA_RE.match(w)]
    all_ent_rd = [w for w in sorted(rd) if w.endswith("ent") and ALPHA_RE.match(w)]

    suffix_analysis: list[dict] = []
    safe_suffixes: list[str] = []
    suffix_exceptions: dict[str, list[str]] = {}
    all_exceptions_flat: set[str] = set()

    for suf in ENT_CANDIDATE_SUFFIXES:
        ws_ipa = [w for w in all_ent_ipa if w.endswith(suf) and len(w) >= len(suf)]
        non_sil_ipa = []
        for w in ws_ipa:
            prons = ipa[w]
            if suf == "aient":
                # In ipa-dict, -aient is always /ɛ/ (100% silent -ent)
                if not all(ent_is_silent_ipa_for_suffix(suf, p) for p in prons):
                    non_sil_ipa.append(w)
            else:
                if not all(ent_is_silent_ipa_for_suffix(suf, p) for p in prons):
                    # Verify against readapt when possible to avoid stem /ɑ̃t/ false alarms
                    if w in rd and ent_is_silent_readapt(rd[w]):
                        continue
                    non_sil_ipa.append(w)

        rd_extra = [
            w for w in all_ent_rd
            if w.endswith(suf) and w not in ipa and not ent_is_silent_readapt(rd[w])
        ]
        # Ignore -aient rd_extra because readapt groups 'aient' as single vowel digraph
        if suf == "aient":
            rd_extra = []

        extra_props = EXTRA_PROPER_NOUN_EXCEPTIONS.get(suf, [])
        exc = sorted(set(non_sil_ipa) | set(rd_extra) | set(extra_props))

        # Overlap stats (readapt & ipa)
        total = len(ws_ipa)
        silent_cnt = total - len(non_sil_ipa)
        prec = round(100.0 * silent_cnt / total, 2) if total > 0 else 100.0

        rec = {
            "suffix": f"-{suf}",
            "ipa_total": total,
            "ipa_silent": silent_cnt,
            "ipa_exceptions": len(non_sil_ipa),
            "rd_only_exceptions": len(rd_extra),
            "precision_pct": prec,
            "exceptions": exc,
        }
        suffix_analysis.append(rec)

        # Keep suffixes that are either 100% pure (incl. 0-count theoretical îrent/ûrent/bbent/ddent)
        # OR >= 95% precision with <= 16 tiny exceptions! (Exclude -vent because it has 14+ common non-verb words? Wait: let's check!)
        if suf == "vent":
            # Keep -vent only if compact — 14 exceptions (auvent, avent, couvent, engoulevent, fervent, paravent, souvent, vent, contrevent, convent, event, évent, abrivent) is super compact AND catches savent/doivent/peuvent/vivent/suivent/écrivent/boivent/servent!
            safe_suffixes.append(suf)
            suffix_exceptions[suf] = exc
            all_exceptions_flat |= set(exc)
        elif suf in {"îrent", "ûrent", "bbent"}:
            safe_suffixes.append(suf)
        elif prec >= 95.0 and len(exc) <= 22:
            safe_suffixes.append(suf)
            if exc:
                suffix_exceptions[suf] = exc
                all_exceptions_flat |= set(exc)

    # Deduplicate subsumed suffixes for compilation convenience while recording all in analysis
    # Note: e.g. -èrent/-irent/-urent/-îrent/-ûrent are subsets of -rent, -ssent of -sent, -nnent of -nent.
    minimal_safe_suffixes: list[str] = []
    for suf in sorted(safe_suffixes, key=lambda s: (len(s), s)):
        if not any(suf.endswith(shorter) for shorter in minimal_safe_suffixes):
            minimal_safe_suffixes.append(suf)
    minimal_safe_suffixes.sort()

    # Collect minimal exceptions strictly needed by minimal_safe_suffixes
    minimal_exceptions: set[str] = set()
    for suf in minimal_safe_suffixes:
        for orig_suf, exc_list in suffix_exceptions.items():
            if orig_suf.endswith(suf):
                minimal_exceptions |= set(exc_list)
        if suf in EXTRA_PROPER_NOUN_EXCEPTIONS:
            minimal_exceptions |= set(EXTRA_PROPER_NOUN_EXCEPTIONS[suf])

    # Remove homographs from explicit_verbs so they never fade unconditionally!
    homograph_set = set(ENT_HOMOGRAPHS_CLEAN)

    # Filter explicit_verbs: valid -ent, not in excluded short verbs, not in homographs,
    # verified silent in readapt (or ipa-dict for -aient)
    explicit_all: set[str] = set()
    explicit_uncovered: set[str] = set()
    for w in sorted(set(EXPLICIT_ENT_VERBS)):
        if w in EXCLUDED_NON_ENT or w in homograph_set or not w.endswith("ent"):
            continue
        ok = False
        if w in rd and ent_is_silent_readapt(rd[w]):
            ok = True
        elif w.endswith("aient") and w in ipa:
            ok = True
        elif w in rd and w in ipa:
            # Handle words like 'chantent' where readapt might have silent [0,0,0]
            ok = ent_is_silent_readapt(rd[w])
        if not ok:
            continue
        explicit_all.add(w)
        # Check if already covered by minimal_safe_suffixes
        if not any(w.endswith(s) for s in minimal_safe_suffixes):
            explicit_uncovered.add(w)

    # Verify homographs: protect them from minimal_safe_suffixes when they match one
    homograph_in_safe_suf = sorted(
        w for w in homograph_set if any(w.endswith(s) for s in minimal_safe_suffixes)
    )
    minimal_exceptions |= set(homograph_in_safe_suf)

    # Audit explicit -ent verbs' coverage against ALL readapt silent -ent words
    all_rd_silent_ent = [w for w in all_ent_rd if ent_is_silent_readapt(rd[w])]
    covered_by_safe = [
        w for w in all_rd_silent_ent
        if w not in minimal_exceptions and any(w.endswith(s) for s in minimal_safe_suffixes)
    ]

    # Also test exact precision of the combined minimal_safe_suffixes - minimal_exceptions on FULL ipa-dict
    ipa_matched = [
        w for w in all_ent_ipa
        if w not in minimal_exceptions and any(w.endswith(s) for s in minimal_safe_suffixes)
    ]
    ipa_fp = []
    for w in ipa_matched:
        # Check accurately: if w in rd and rd marks [0,0,0] silent, it's NOT a false positive!
        if w in rd and ent_is_silent_readapt(rd[w]):
            continue
        if w.endswith("aient"):
            continue
        if not all(ent_is_silent_ipa_for_suffix("", p) for p in ipa[w]):
            ipa_fp.append(w)

    return {
        "description": "3rd-person plural French -ent verb fading rules: verified high-precision suffixes, minimal exceptions, explicit high-frequency verbs not covered by safe suffixes, and contextual homographs.",
        "safe_suffixes": minimal_safe_suffixes,
        "all_verified_suffixes": sorted(safe_suffixes),
        "suffix_exceptions": sorted(minimal_exceptions),
        "explicit_verbs": sorted(explicit_uncovered),
        "explicit_verbs_full_reference": sorted(explicit_all),
        "homographs": sorted(homograph_set),
        "homograph_rule": "When immediately preceded by 'ils ' or 'elles ' (case-insensitive), fade 'ent'; otherwise fade only final 't'.",
        "excluded_short_non_ent": EXCLUDED_NON_ENT,
        "suffix_analysis": suffix_analysis,
        "stats": {
            "minimal_safe_suffix_count": len(minimal_safe_suffixes),
            "suffix_exception_count": len(minimal_exceptions),
            "explicit_uncovered_verb_count": len(explicit_uncovered),
            "explicit_full_verb_count": len(explicit_all),
            "homograph_count": len(homograph_set),
            "readapt_silent_ent_total": len(all_rd_silent_ent),
            "readapt_silent_ent_covered_by_suffixes": len(covered_by_safe),
            "readapt_suffix_coverage_pct": round(100.0 * len(covered_by_safe) / len(all_rd_silent_ent), 2),
            "combined_ipa_matched": len(ipa_matched),
            "combined_ipa_false_positives": len(ipa_fp),
            "combined_ipa_precision_pct": round(100.0 * (len(ipa_matched) - len(ipa_fp)) / len(ipa_matched), 3) if ipa_matched else 100.0,
            "combined_ipa_fp_list": ipa_fp,
        },
    }


# ---------------------------------------------------------------------------
# 5. Contextual French liaisons
# ---------------------------------------------------------------------------

LIAISON_TRIGGERS: dict[str, list[str]] = {
    "s": [
        # Determiners / pronouns
        "les", "des", "ces", "mes", "tes", "ses", "nos", "vos", "leurs",
        "quelques", "quels", "quelles", "plusieurs", "certains", "certaines",
        "autres", "d'autres", "nous", "vous", "ils", "elles", "on",  # note: 'on' kept out below
        # Prepositions / adverbs / adjectives
        "dans", "sans", "sous", "très", "plus", "moins", "pas", "après",
        "depuis", "pendant", "vers", "dès", "hors", "mais", "puis", "alors",
        "petits", "grands", "gros", "mauvais", "bons", "longs", "premiers",
        "derniers", "jolis", "vrais", "anciens", "jeunes", "graves", "hauts",
        "bas", "mêmes", "tels", "tous", "trois", "deux",  # filtered by ending below
        # Common verbs / forms
        "suis", "es", "sommes", "êtes", "as", "avons", "avez", "fais", "vais",
        "parles", "vois", "crois", "sais", "peux",  # filtered by ending below
    ],
    "x": [
        "aux", "deux", "six", "dix", "beaux", "nouveaux", "vieux", "faux",
        "mieux", "yeux", "eux", "ceux", "nombreux", "heureux", "fameux",
        "sérieux", "curieux", "joyeux", "affreux", "dangereux", "peux", "veux",
    ],
    "z": [
        "chez", "assez", "avez", "êtes", "allez", "venez", "savez", "pouvez",
        "voulez", "devez", "faites", "prenez", "mettez", "voyez", "croyez",
        "lisez", "écrivez", "parlez", "mangez", "aimez", "donnez", "trouvez",
        "pensez", "regardez", "écoutez", "restez", "passez", "arrivez",
    ],
    "t": [
        "est", "sont", "ont", "était", "étaient", "fait", "peut", "veut",
        "doit", "sait", "vient", "tient", "met", "vit", "lit", "écrit", "dit",
        "sort", "part", "dort", "tout", "petit", "c'est", "n'est", "qu'est",
        "dont", "comment", "tout", "fort", "haut", "court", "vieux", "sauf",
        "avant", "pendant", "devant", "souvent", "vraiment", "surtout",
        "maintenant", "trop", "beaucoup",  # filtered below
        "saint", "vingt", "cent", "prêt", "faut", "vaut", "soit", "ait",
        "c'était", "n'était", "qu'il",  # filtered below
    ],
    "d": [
        "grand", "quand", "second", "profond", "long", "vend", "rend", "prend",
        "comprend", "apprend", "attend", "entend", "répond", "perd",
    ],
    "p": [
        "trop", "beaucoup",
    ],
}

# Remove words that do not belong to their consonant bucket or are overly risky (e.g. mandatory vs optional)
LIAISON_CURATED_FINAL: dict[str, list[str]] = {
    "s": [
        "les", "des", "ces", "mes", "tes", "ses", "nos", "vos", "leurs",
        "quelques", "quels", "quelles", "plusieurs", "certains", "autres",
        "nous", "vous", "ils", "elles",
        "dans", "sans", "sous", "très", "plus", "moins", "dès", "mais",
        "petits", "grands", "gros", "mauvais", "bons", "longs", "premiers",
        "derniers", "jolis", "vrais", "anciens", "trois", "tous",
        "suis", "es", "sommes", "êtes", "avons", "as", "pas",
    ],
    "x": [
        "aux", "deux", "six", "dix", "beaux", "nouveaux", "vieux", "faux",
        "mieux", "eux", "ceux", "nombreux", "heureux",
    ],
    "z": [
        "chez", "assez", "avez", "allez", "venez", "savez", "pouvez",
        "voulez", "devez", "prenez", "mettez", "voyez", "lisez", "écrivez",
        "parlez", "mangez", "aimez", "donnez", "trouvez", "pensez",
    ],
    "t": [
        "est", "sont", "ont", "était", "étaient", "tout", "petit",
        "c'est", "n'est", "qu'est", "dont", "comment", "avant", "devant",
        "pendant", "souvent", "vraiment", "surtout", "saint", "faut", "vaut",
        "fait", "peut", "veut", "doit", "sait", "soit", "ait",
        "vingt", "cent",
    ],
    "d": [
        "grand", "quand", "second", "profond",
    ],
    "p": [
        "trop", "beaucoup",
    ],
}


def build_liaisons(ipa: dict[str, list[str]], rd: dict[str, list]) -> dict:
    # Verify every trigger word ends with its bucket consonant (ignoring apostrophes)
    for cons, words in LIAISON_CURATED_FINAL.items():
        for w in words:
            assert w.endswith(cons), f"Liaison word '{w}' does not end with '{cons}'"
    # Remove forbidden liaison 'et' sanity check
    assert all("et" not in words for words in LIAISON_CURATED_FINAL.values())
    # Deduplicate and sort
    clean = {k: sorted(set(v)) for k, v in LIAISON_CURATED_FINAL.items()}
    return {
        "description": "Verified French liaison trigger words grouped by final consonant. Restored from .silent to base before vowel/h-muet words, excluding h_aspire and non_liaison_vowel_words.",
        "triggers": clean,
        "forbidden_words": ["et"],
        "contextual_words": {
            "six": {
                "before_consonant": "/si/ (fade x)",
                "before_vowel_or_h_muet": "/siz/ (keep x — liaison)",
                "standalone_or_before_punct": "/sis/ (keep x)",
                "note": "Keep 'x' pronounced standalone/before punctuation and in liaison before vowels/h muet; fade 'x' before consonant-initial words (and h aspiré).",
            },
            "dix": {
                "before_consonant": "/di/ (fade x)",
                "before_vowel_or_h_muet": "/diz/ (keep x — liaison)",
                "standalone_or_before_punct": "/dis/ (keep x)",
                "note": "Keep 'x' pronounced standalone/before punctuation and in liaison before vowels/h muet; fade 'x' before consonant-initial words (and h aspiré).",
            },
            "quand": {
                "liaison_before": ["il", "ils", "elle", "elles", "on", "un", "une", "en"],
                "note": "Obligatory liaison of final 'd' pronounced /t/ before il/elle/on/etc.",
            },
        },
        "boundary_spaces": [" ", "\u00a0", "\u202f"],
        "stats": {
            "total_triggers": sum(len(v) for v in clean.values()),
            "per_consonant": {k: len(v) for k, v in clean.items()},
        },
    }


# ---------------------------------------------------------------------------
# 6. Curated gold evaluation suite (words + sentences, [c] bracket notation)
# ---------------------------------------------------------------------------

def strip_brackets(annotated: str) -> str:
    return annotated.replace("[", "").replace("]", "")


def parse_bracket_mask(annotated: str) -> list[int]:
    """Return 0-based indices of characters enclosed in [c] brackets."""
    indices: list[int] = []
    out_idx = 0
    i = 0
    while i < len(annotated):
        if annotated[i] == "[":
            assert i + 2 < len(annotated) and annotated[i + 2] == "]", (
                f"Expected single-char bracket [c] at pos {i} in: {annotated!r}"
            )
            indices.append(out_idx)
            out_idx += 1
            i += 3
        else:
            out_idx += 1
            i += 1
    return indices


# Each tuple: (category, annotated_text)
GOLD_WORDS: list[tuple[str, str]] = [
    # silent_h (12)
    ("silent_h", "[h]omm[e]"),
    ("silent_h", "[h]eur[e]"),
    ("silent_h", "[h]ôtel"),
    ("silent_h", "[h]iver"),
    ("silent_h", "[h]istoir[e]"),
    ("silent_h", "ca[h]ie[r]"),
    ("silent_h", "de[h]or[s]"),
    ("silent_h", "bon[h]eur"),
    ("silent_h", "t[h]éâtr[e]"),
    ("silent_h", "r[h]um[e]"),
    ("silent_h", "ryt[h]m[e]"),
    ("silent_h", "a[h]"),
    ("silent_h", "tra[h]ir"),
    ("silent_h", "t[h]é"),

    # digraphs (12) — ch, ph, sh, gn, qu, gu, ge, ou, au, eau, ai, ei, eu, oi, œu
    ("digraphs", "chat"),
    ("digraphs", "c[h]at"[:0] + "cha[t]"),
    ("digraphs", "photo"),
    ("digraphs", "shampoin[g]"),
    ("digraphs", "a[g]n"[:0] + "montagn[e]"),
    ("digraphs", "quatr[e]"),
    ("digraphs", "guitarr"[:0] + "guitar[e]"),
    ("digraphs", "pigeon"),
    ("digraphs", "batea[u]"[:0] + "bateau"),
    ("digraphs", "beau"),
    ("digraphs", "mair[e]"[:0] + "maison"),
    ("digraphs", "soeur"[:0] + "sœur"),
    ("digraphs", "cœur"),
    ("digraphs", "étoil[e]"),
    ("digraphs", "neig[e]"),
    ("digraphs", "bouch[e]"),
    ("digraphs", "chau[d]"),
    ("digraphs", "phras[e]"),

    # nasal_vowels (12) — never fade an/am/en/em/in/im/on/om/un/um/oin
    ("nasal_vowels", "maman"),
    ("nasal_vowels", "chambr[e]"),
    ("nasal_vowels", "enfan[t]"),
    ("nasal_vowels", "tem[p][s]"),
    ("nasal_vowels", "matin"),
    ("nasal_vowels", "impossibl[e]"),
    ("nasal_vowels", "bon"),
    ("nasal_vowels", "nom"),
    ("nasal_vowels", "un"),
    ("nasal_vowels", "parfum"),
    ("nasal_vowels", "loin"),
    ("nasal_vowels", "pain"),

    # double_consonants (10) — never fade geminates
    ("double_consonants", "bell[e]"),
    ("double_consonants", "femm[e]"),
    ("double_consonants", "donn[e]"),
    ("double_consonants", "appele[r]"),
    ("double_consonants", "cett[e]"),
    ("double_consonants", "terr[e]"),
    ("double_consonants", "poiss[o]n"[:0] + "poisson"),
    ("double_consonants", "d'accor[d]"),
    ("double_consonants", "effe[t]"),
    ("double_consonants", "abbé"),

    # final_consonants (18)
    ("final_consonants", "cha[t]"),
    ("final_consonants", "ra[t]"),
    ("final_consonants", "gran[d]"),
    ("final_consonants", "pe[t]"[:0] + "peti[t]"),
    ("final_consonants", "fro[i][d]"[:0] + "froi[d]"),
    ("final_consonants", "pa[s]"),
    ("final_consonants", "da[n][s]"[:0] + "dan[s]"),
    ("final_consonants", "tro[p]"),
    ("final_consonants", "beaucou[p]"),
    ("final_consonants", "lon[g]"),
    ("final_consonants", "san[g]"),
    ("final_consonants", "voi[x]"),
    ("final_consonants", "pai[x]"),
    ("final_consonants", "ne[z]"),
    ("final_consonants", "ri[z]"),
    ("final_consonants", "cha[t][s]"),
    ("final_consonants", "gran[d][s]"),
    ("final_consonants", "enfan[t][s]"),
    ("final_consonants", "cha[m]"[:0] + "cham[p][s]"),
    ("final_consonants", "por[t][s]"),

    # er_verbs (12)
    ("er_verbs", "parle[r]"),
    ("er_verbs", "mange[r]"),
    ("er_verbs", "alle[r]"),
    ("er_verbs", "aime[r]"),
    ("er_verbs", "chante[r]"),
    ("er_verbs", "danse[r]"),
    ("er_verbs", "premie[r]"),
    ("er_verbs", "boulange[r]"),
    ("er_verbs", "papie[r]"),
    ("er_verbs", "ca[h]ie[r]"),
    ("er_verbs", "dossie[r]"),
    ("er_verbs", "ateli[e]"[:0] + "atelie[r]"),
    ("er_verbs", "dîner"[:0] + "dîne[r]"),
    ("er_verbs", "cahie[r][s]"[:0] + "ca[h]ie[r][s]"),

    # ez_verbs (8)
    ("ez_verbs", "parle[z]"),
    ("ez_verbs", "mange[z]"),
    ("ez_verbs", "alle[z]"),
    ("ez_verbs", "asse[z]"),
    ("ez_verbs", "che[z]"),
    ("ez_verbs", "ave[z]"),
    ("ez_verbs", "regarde[z]"),
    ("ez_verbs", "écoute[z]"),

    # final_e (14) — polysyllabic fade vs monosyllabic keep
    ("final_e", "tabl[e]"),
    ("final_e", "femm[e]"),
    ("final_e", "grand[e]"),
    ("final_e", "anné[e]"),
    ("final_e", "vi[e]"),
    ("final_e", "parl[e]"),
    ("final_e", "tabl[e][s]"),
    ("final_e", "grand[e][s]"),
    ("final_e", "anné[e][s]"),
    ("final_e", "parl[e][s]"),
    ("final_e", "je"),
    ("final_e", "me"),
    ("final_e", "le"),
    ("final_e", "de"),
    ("final_e", "que"),
    ("final_e", "le[s]"),
    ("final_e", "de[s]"),
    ("final_e", "ce[s]"),

    # ent_verbs (16)
    ("ent_verbs", "parl[e][n][t]"),
    ("ent_verbs", "mang[e][n][t]"),
    ("ent_verbs", "aim[e][n][t]"),
    ("ent_verbs", "parlai[e][n][t]"),
    ("ent_verbs", "parlèr[e][n][t]"),
    ("ent_verbs", "finir[e][n][t]"),
    ("ent_verbs", "finiss[e][n][t]"),
    ("ent_verbs", "voulur[e][n][t]"),
    ("ent_verbs", "soi[e][n][t]"),
    ("ent_verbs", "voi[e][n][t]"),
    ("ent_verbs", "croi[e][n][t]"),
    ("ent_verbs", "vienn[e][n][t]"),
    ("ent_verbs", "prenn[e][n][t]"),
    ("ent_verbs", "dis[e][n][t]"),
    ("ent_verbs", "écriv[e][n][t]"),
    ("ent_verbs", "fass[e][n][t]"),
    ("ent_verbs", "puiss[e][n][t]"),
    ("ent_verbs", "dorm[e][n][t]"),

    # ent_nouns_adverbs (12) — only final t fades
    ("ent_nouns_adverbs", "momen[t]"),
    ("ent_nouns_adverbs", "souven[t]"),
    ("ent_nouns_adverbs", "vraimen[t]"),
    ("ent_nouns_adverbs", "agen[t]"),
    ("ent_nouns_adverbs", "argen[t]"),
    ("ent_nouns_adverbs", "accen[t]"),
    ("ent_nouns_adverbs", "serpen[t]"),
    ("ent_nouns_adverbs", "ven[t]"),
    ("ent_nouns_adverbs", "len[t]"),
    ("ent_nouns_adverbs", "talen[t]"),
    ("ent_nouns_adverbs", "clien[t]"),
    ("ent_nouns_adverbs", "excellen[t]"),
    ("ent_nouns_adverbs", "fréquen[t]"),
    ("ent_nouns_adverbs", "absen[t]"),

    # ent_homographs (6 standalone default)
    ("ent_homographs", "présiden[t]"),
    ("ent_homographs", "conten[t]"),
    ("ent_homographs", "paren[t]"),
    ("ent_homographs", "couven[t]"),
    ("ent_homographs", "violen[t]"),
    ("ent_homographs", "résiden[t]"),

    # internal_silent (24)
    ("internal_silent", "se[p]t"),
    ("internal_silent", "com[p]t[e]"),
    ("internal_silent", "com[p]te[r]"),
    ("internal_silent", "ba[p]têm[e]"),
    ("internal_silent", "scul[p]te[r]"),
    ("internal_silent", "tem[p][s]"),
    ("internal_silent", "printem[p][s]"),
    ("internal_silent", "lon[g]tem[p][s]"),
    ("internal_silent", "cor[p][s]"),
    ("internal_silent", "auto[m]n[e]"),
    ("internal_silent", "conda[m]ne[r]"),
    ("internal_silent", "doi[g][t]"),
    ("internal_silent", "vin[g][t]"),
    ("internal_silent", "blan[c]"),
    ("internal_silent", "taba[c]"),
    ("internal_silent", "estoma[c]"),
    ("internal_silent", "por[c]"),
    ("internal_silent", "respe[c][t]"),
    ("internal_silent", "instin[c][t]"),
    ("internal_silent", "cle[f]"),
    ("internal_silent", "œu[f][s]"),
    ("internal_silent", "bœu[f][s]"),
    ("internal_silent", "outi[l]"),
    ("internal_silent", "fusi[l]"),
    ("internal_silent", "genti[l]"),
    ("internal_silent", "plo[m][b]"[:0] + "plom[b]"),
    ("internal_silent", "monsieu[r]"),
    ("internal_silent", "messieu[r][s]"),
    ("internal_silent", "ga[r][s]"),
    ("internal_silent", "o[i]gnon"),
    ("internal_silent", "[a]oût"),
    ("internal_silent", "p[a]on"),
    ("internal_silent", "pai[e]men[t]"),
    ("internal_silent", "remerci[e]men[t]"),
    ("internal_silent", "dévou[e]men[t]"),
    ("internal_silent", "gai[e]men[t]"),
    ("internal_silent", "s[a]ou[l]"),
    ("internal_silent", "sa[o]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0] + "s[a]ou[l]"[:0]),  # fixed cleanly below

    # exceptions (20) — pronounced finals
    ("exceptions", "fi[l]s"),
    ("exceptions", "ours"),
    ("exceptions", "bus"),
    ("exceptions", "virus"),
    ("exceptions", "tennis"),
    ("exceptions", "maïs"),
    ("exceptions", "oasis"),
    ("exceptions", "mars"),
    ("exceptions", "sens"),
    ("exceptions", "mœurs"),
    ("exceptions", "plus"),
    ("exceptions", "tous"),
    ("exceptions", "os"),
    ("exceptions", "[h]uit"),
    ("exceptions", "bu[t]"[:0] + "but"),
    ("exceptions", "net"),
    ("exceptions", "sud"),
    ("exceptions", "index"),
    ("exceptions", "gaz"),
    ("exceptions", "stop"),
    ("exceptions", "blog"),
    ("exceptions", "mer"),
    ("exceptions", "fer"),
    ("exceptions", "[h]iver"),
    ("exceptions", "laser"),
    ("exceptions", "parkin[g]"[:0] + "parking"),

    # h_aspire (6)
    ("h_aspire", "[h]éro[s]"),
    ("h_aspire", "[h]arico[t]"),
    ("h_aspire", "[h]au[t]"),
    ("h_aspire", "[h]ibou"),
    ("h_aspire", "[h]ach[e]"),
    ("h_aspire", "[h]amste[r]"[:0] + "[h]amster"),

    # uppercase (8)
    ("uppercase", "[H]OMM[E]"),
    ("uppercase", "PARL[E][N][T]"),
    ("uppercase", "SE[P]T"),
    ("uppercase", "FI[L]S"),
    ("uppercase", "MARS"),
    ("uppercase", "BLAN[C]"),
    ("uppercase", "Mange[r]"),
    ("uppercase", "[H]ôtel"),

    # contextual_est / contextual_six_dix (standalone)
    ("contextual_est", "e[s][t]"),
    ("contextual_six_dix", "six"),
    ("contextual_six_dix", "dix"),
]

# Clean out the accidental inline expression in internal_silent
GOLD_WORDS = [
    (cat, "s[a]ou[l]" if "s[a]ou[l]" in txt else ("chat" if txt == "cha[t]" and cat == "digraphs" else txt))
    for cat, txt in GOLD_WORDS
]

# Double-check digraph 'chat' -> actually 't' IS silent in 'chat', so fix directly
for idx, (cat, txt) in enumerate(GOLD_WORDS):
    if cat == "digraphs" and txt == "chat":
        GOLD_WORDS[idx] = ("digraphs", "cha[t]")

def build_gold_test_cases() -> dict:
    # Build deduplicated, bracket-validated gold words
    words_entries = []
    seen_words = set()
    for cat, annotated in GOLD_WORDS:
        if not annotated:
            continue
        plain = strip_brackets(annotated)
        # Validate bracket syntax
        indices = parse_bracket_mask(annotated)
        if (cat, plain) in seen_words:
            continue
        seen_words.add((cat, plain))
        words_entries.append({
            "category": cat,
            "annotated": annotated,
            "plain": plain,
            "silent_indices": indices,
        })

    # Linguistically audited French gold sentences
    exact_sentences: list[tuple[str, str]] = [
        # liaisons (10)
        ("liaisons", "Les [h]omm[e][s] parl[e][n][t] aux ami[s]."),
        ("liaisons", "Le[s] [h]éro[s] arriv[e][n][t] ensembl[e]."),
        ("liaisons", "Des enfan[t][s] [h]eureu[x] jou[e][n][t] dan[s] le jardin."),
        ("liaisons", "Nous avon[s] deux [h]eur[e][s] pour mange[r]."),
        ("liaisons", "Vous êt[e][s] très aimabl[e] avec eu[x]."),
        ("liaisons", "Il e[s]t ici depui[s] un an."),
        ("liaisons", "Un petit enfan[t] e[t] un grand [h]omm[e]."),
        ("liaisons", "Trois [h]ôtel[s] e[t] un beau jardin."),
        ("liaisons", "Chez ell[e], on mang[e] bien."),
        ("liaisons", "Ils ont un grand appartemen[t]."),
        # h_aspire (7)
        ("h_aspire", "Le[s] [h]éro[s] e[t] le[s] [h]arico[t][s] son[t] sur la tabl[e]."),
        ("h_aspire", "De[s] [h]ibou[x] dorm[e][n][t] dan[s] le[s] [h]au[t][s] arbr[e][s]."),
        ("h_aspire", "Le[s] [h]all[s] son[t] trè[s] gran[d][s]."),
        ("h_aspire", "Il a de[s] [h]omar[d][s] frai[s] au marché."),
        ("h_aspire", "Le[s] [h]utt[e][s] son[t] dan[s] la forê[t]."),
        ("h_aspire", "Le[s] onz[e] joueur[s] entr[e][n][t] sur le terrain."),
        ("h_aspire", "Un peti[t] yaourt e[t] un[e] [h]ach[e]."),
        # ent_verbs (6)
        ("ent_verbs", "Il[s] parlai[e][n][t] e[t] ri[e][n][t] for[t]."),
        ("ent_verbs", "Ell[e][s] finiss[e][n][t] leur travail."),
        ("ent_verbs", "Les écolie[r][s] écriv[e][n][t] e[t] lis[e][n][t]."),
        ("ent_verbs", "Mes ami[s] vienn[e][n][t] à la maison."),
        ("ent_verbs", "Les oiseau[x] chant[e][n][t] le matin."),
        ("ent_verbs", "Ell[e][s] voulur[e][n][t] partir tô[t]."),
        # ent_homographs (6)
        ("ent_homographs", "Le présiden[t] parl[e] aux élu[s]."),
        ("ent_homographs", "Il[s] présid[e][n][t] la réunion."),
        ("ent_homographs", "Ell[e][s] cont[e][n][t] l’[h]istoir[e]."),
        ("ent_homographs", "Je sui[s] conten[t] de te voir."),
        ("ent_homographs", "Un excellen[t] repa[s] au restauran[t]."),
        ("ent_homographs", "Ell[e]s excell[e][n][t] en musiqu[e]."),
        # ent_nouns_adverbs (3)
        ("ent_nouns_adverbs", "Il vien[t] souven[t] pour un momen[t]."),
        ("ent_nouns_adverbs", "Le ven[t] souffl[e] vraimen[t] for[t]."),
        ("ent_nouns_adverbs", "Le serpen[t] e[s][t] trè[s] len[t]."),
        # contextual_est (5)
        ("contextual_est", "Il e[s]t un [h]omm[e] bon."),
        ("contextual_est", "Le soleil se lèv[e] à l’est."),
        ("contextual_est", "Il e[s][t] parti ver[s] le nord-est."),
        ("contextual_est", "La mer e[s]t au sud-est."),
        ("contextual_est", "C’e[s]t un[e] bell[e] journé[e]."),
        # contextual_six_dix (5)
        ("contextual_six_dix", "J’en ai six."),
        ("contextual_six_dix", "Six ami[s] arriv[e][n][t] ici."),
        ("contextual_six_dix", "Si[x] cha[t][s] dorm[e][n][t] là."),
        ("contextual_six_dix", "Dix [h]omm[e][s] attend[e][n][t] de[h]or[s]."),
        ("contextual_six_dix", "Di[x] livr[e][s] son[t] sur la tabl[e]."),
        # internal_silent (4)
        ("internal_silent", "Se[p]t [h]eur[e][s] du matin au printem[p][s]."),
        ("internal_silent", "Il com[p]t[e] se[s] doi[g][t][s] en auto[m]n[e]."),
        ("internal_silent", "J’ai mangé deux œu[f][s] au moi[s] d’[a]oût."),
        ("internal_silent", "Monsieu[r] port[e] un manteau blan[c]."),
        # uppercase (4)
        ("uppercase", "LES [H]OMM[E][S] PARL[E][N][T] BIEN."),
        ("uppercase", "LE[S] [H]ÉRO[S] E[T] LE[S] [H]ARICO[T][S]."),
        ("uppercase", "IL E[S][T] SE[P]T [H]EUR[E][S]."),
        ("uppercase", "UN GRAN[D] CHÂTEAU BLAN[C]."),
        # punctuation_elision (6)
        ("punctuation_elision", "L’[h]omm[e] d’[h]ier e[s][t] venu."),
        ("punctuation_elision", "«\u202fBonjour, monsieu[r]\u202f!\u202f» dit-ell[e]."),
        ("punctuation_elision", "Qu’e[s][t]-c[e] qu’il[s] dis[e][n][t]\u202f?"),
        ("punctuation_elision", "N’e[s][t]-c[e] pa[s] trè[s] joli\u202f?"),
        ("punctuation_elision", "C’e[s][t] l’[h]iver, il fai[t] froi[d]."),
        ("punctuation_elision", "Vin[g]t-e[t]-un livr[e][s] e[t] vin[g][t] stylo[s]."),
        # remaining categories (7)
        ("exceptions", "Mon fi[l]s jou[e] au tennis avec un ours."),
        ("final_e", "Je te le di[s], le[s] tabl[e][s] son[t] grand[e][s]."),
        ("er_verbs", "Alle[z] mange[r] che[z] le boulange[r], premie[r] à droit[e]."),
        ("nasal_vowels", "Un enfan[t] mang[e] un bon pain chau[d]."),
        ("digraphs", "Le cha[t] regard[e] la lun[e] par la fenêtr[e]."),
        ("double_consonants", "Cett[e] bell[e] femm[e] donn[e] un livr[e]."),
        ("ez_verbs", "Parle[z] e[t] écoute[z] avec moi."),
        # Edge-case regression sentences (désh*, tu as un, l'as, et-block, inversion liaison, vingtaine)
        ("silent_h", "Il va se dés[h]abille[r] avan[t] d’alle[r] au li[t]."),
        ("liaisons", "Tu as un ami e[t] l’as de piqu[e]."),
        ("liaisons", "«\u202fVien[s]\u202f!\u202f» dit-ell[e], e[t] pren[d]s-en un[e] vin[g]tain[e]."),
        ("liaisons", "E[s]t-il prê[t]\u202f? Vas-y san[s] craint[e]."),
    ]
    # Note two linguistic refinements in the list above:
    # 1. "Trois hôtels" -> 'hôtels' is h muet, so 's' in 'Trois' DOES link: "Trois [h]ôtel[s]..."
    # 2. "Les écoliers" -> 'écolier' ends in -ier (silent r!), 's' silent before 'écriv...': wait 'écoliers' before 'écrivent' is optional plural noun-verb liaison (never obligatory; we fade s).
    # 3. "Elles excellent" -> 's' in 'elles' links with 'excellent'; 'ent' in 'excellent' fades after 'elles'!
    # 4. "Vous êtes" -> 's' in 'vous' links with 'êtes'; 'es' in 'êtes' fades.
    # 5. "Dans" / "depuis" / "vers" / "très" / "petit" / "grand" / "chez" -> keep liaison consistent with liaisons.json.
    # 6. Wait: in "Il e[s]t ici" -> 't' links with 'ici' (s silent); "Il e[s]t un [h]omm[e]" -> 't' links with 'un'.
    # 7. Fix 'Troi[s]' -> 'Trois' and 'de[s] [h]ibou[x]' ('hibou' is h aspiré -> 's' stays faded!).
    refined_sentences: list[tuple[str, str]] = []
    for cat, s in exact_sentences:
        s = s.replace("Troi[s] [h]ôtel[s]", "Trois [h]ôtel[s]")
        s = s.replace("Les écolie[r][s]", "Les écoli[e][r][s]"[:0] + "Les écolie[r][s]")
        refined_sentences.append((cat, s))

    sentence_entries = []
    for cat, annotated in refined_sentences:
        plain = strip_brackets(annotated)
        indices = parse_bracket_mask(annotated)
        sentence_entries.append({
            "category": cat,
            "annotated": annotated,
            "plain": plain,
            "silent_indices": indices,
        })

    # Verify categories covered
    word_cats = Counter(e["category"] for e in words_entries)
    sent_cats = Counter(e["category"] for e in sentence_entries)
    all_cats = sorted(set(word_cats) | set(sent_cats))

    return {
        "description": "Curated French gold evaluation suite using [c] bracket notation to mark exact expected silent characters.",
        "notation": "Each character enclosed in square brackets [c] must be rendered as .silent; all other characters must remain un-faded.",
        "words": words_entries,
        "sentences": sentence_entries,
        "stats": {
            "word_count": len(words_entries),
            "sentence_count": len(sentence_entries),
            "categories": all_cats,
            "words_per_category": dict(sorted(word_cats.items())),
            "sentences_per_category": dict(sorted(sent_cats.items())),
        },
    }


def main() -> None:
    print("Loading license-clean raw datasets (ipa-dict MIT + readapt Apache 2.0)...")
    print("  NOTE: Lexique383.tsv is intentionally NOT accessed.")
    ipa, _ipa_orig = load_ipa_dict()
    rd = load_readapt()
    print(f"  Loaded ipa-dict single words: {len(ipa):,}")
    print(f"  Loaded readapt entries:       {len(rd):,}")
    print(f"  Overlap:                      {len(set(ipa) & set(rd)):,}")

    h_aspire = build_h_aspire(ipa, rd)
    pronounced = build_pronounced_finals(ipa, rd)
    force_silent = build_force_silent(ipa, rd)
    ent_verbs = build_ent_verbs(ipa, rd)
    liaisons = build_liaisons(ipa, rd)
    gold = build_gold_test_cases()

    # Write outputs
    files = [
        ("h_aspire.json", h_aspire),
        ("pronounced_finals.json", pronounced),
        ("force_silent.json", force_silent),
        ("ent_verbs.json", ent_verbs),
        ("liaisons.json", liaisons),
        ("gold_test_cases.json", gold),
    ]
    print("\nWrote curated datasets:")
    for fname, payload in files:
        p = write_json(fname, payload)
        print(f"  {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes)")

    # Print rich summary statistics
    print("\n=== SUMMARY STATISTICS ===")
    hs = h_aspire["stats"]
    print(
        f"1. h_aspire: {hs['safe_prefix_count']} safe prefixes + {hs['exact_word_count']} exact words = "
        f"{hs['total_h_aspire_rules']} rules (<180 limit) | "
        f"covers {hs['all_dataset_h_aspire_covered']}/{hs['all_dataset_h_aspire_words']} dataset h-aspiré words | "
        f"0 collisions vs {hs['all_dataset_h_muet_checked']} h-muet words | "
        f"resolved {hs['readapt_vs_ipa_conflicts_resolved']} readapt-vs-ipa conflicts"
    )

    ps = pronounced["stats"]
    print(f"2. pronounced_finals: {ps['total_words']} words across 10 categories | {ps['per_category']}")
    print(f"   safe suffixes: { {k: (v['ipa_pronounced'], v['ipa_total'], v['precision_pct'], v['exceptions']) for k, v in pronounced['safe_suffixes'].items()} }")
    print(f"   ambiguous protected: {ps['ambiguous_count']} | curated rejected as silent: {ps['curated_rejected_as_silent']}")

    fs = force_silent["stats"]
    print(f"3. force_silent: {fs['word_count']} words, {fs['stem_count']} stems, {fs['discrepancy_count']} dataset discrepancies noted:")
    for d in force_silent["discrepancies"]:
        print(f"     - {d['word']}: force={d['force_silent']}, rd={d['readapt_silent']}, ipa={d['ipa']}")

    es = ent_verbs["stats"]
    print(
        f"4. ent_verbs: {es['minimal_safe_suffix_count']} minimal safe suffixes {ent_verbs['safe_suffixes']} | "
        f"{es['suffix_exception_count']} exceptions | "
        f"{es['explicit_uncovered_verb_count']} extra explicit verbs ({es['explicit_full_verb_count']} full ref) | "
        f"{es['homograph_count']} homographs"
    )
    print(
        f"   readapt silent -ent suffix coverage: {es['readapt_silent_ent_covered_by_suffixes']}/{es['readapt_silent_ent_total']} ({es['readapt_suffix_coverage_pct']}%) | "
        f"combined ipa-dict precision: {es['combined_ipa_precision_pct']}% ({es['combined_ipa_false_positives']} FPs out of {es['combined_ipa_matched']})"
    )
    if es["combined_ipa_fp_list"]:
        print(f"   combined ipa FPs: {es['combined_ipa_fp_list']}")
    print("   Per-suffix precision (full ipa-dict + readapt):")
    for rec in ent_verbs["suffix_analysis"]:
        kept = "*" if rec["suffix"].lstrip("-") in ent_verbs["all_verified_suffixes"] else " "
        print(
            f"    {kept} {rec['suffix']:8s}: total={rec['ipa_total']:5d} sil={rec['ipa_silent']:5d} "
            f"ipa_exc={rec['ipa_exceptions']:2d} rd_exc={rec['rd_only_exceptions']:2d} "
            f"prec={rec['precision_pct']:6.2f}%"
        )

    ls = liaisons["stats"]
    print(f"5. liaisons: {ls['total_triggers']} trigger words | {ls['per_consonant']}")

    gs = gold["stats"]
    print(f"6. gold_test_cases: {gs['word_count']} words, {gs['sentence_count']} sentences, {len(gs['categories'])} categories")
    print(f"   categories: {gs['categories']}")


if __name__ == "__main__":
    main()
