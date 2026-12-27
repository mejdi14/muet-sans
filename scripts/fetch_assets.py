#!/usr/bin/env python3
"""Fetch upstream raw assets for building and evaluating Muet Sans.

Downloads the upstream base font and linguistic datasets into `data/raw/`:
- `Geist-Regular.ttf` (SIL OFL 1.1) — base font
- `ipa-dict-fr_FR.txt` (MIT) — French word-to-IPA lexicon
- `readapt-fr.json` (Apache-2.0) — French reading/grapheme rules
- `Lexique383.tsv` (CC BY-SA 4.0) — independent offline evaluation benchmark only
  (NEVER embedded into or used to generate the font)
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

USER_AGENT = "MuetSans-AssetFetcher/1.0 (+https://github.com/muet-sans)"

GEIST_ZIP_URL = (
    "https://github.com/vercel/geist-font/releases/download/v1.10.0/geist-font-v1.10.0.zip"
)
GEIST_ZIP_MEMBER = "geist-font/Geist/ttf/Geist-Regular.ttf"

DIRECT_ASSETS = [
    (
        "ipa-dict-fr_FR.txt",
        "https://raw.githubusercontent.com/open-dict-data/ipa-dict/master/data/fr_FR.txt",
        "MIT French IPA dictionary",
    ),
    (
        "readapt-fr.json",
        "https://raw.githubusercontent.com/ContentSquare/readapt/master/packages/dictionaries/src/fr/fr.json",
        "Apache-2.0 French reading dictionary",
    ),
]

# Independent offline evaluation benchmark only — DO NOT embed in font or GSUB rules (CC BY-SA 4.0).
EVAL_ASSET = (
    "Lexique383.tsv",
    "https://www.lexique.org/databases/Lexique383/Lexique383.tsv",
    "Independent offline evaluation benchmark only (not for font embedding)",
)


def download_file(url: str, dest: Path, timeout: int = 120) -> None:
    """Stream `url` to `dest` atomically using a temporary partial file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp_path.open("wb") as out:
            shutil.copyfileobj(resp, out)
        if tmp_path.stat().st_size == 0:
            raise RuntimeError(f"Downloaded empty file from {url}")
        tmp_path.replace(dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def fetch_geist_ttf(dest: Path, force: bool = False) -> None:
    """Download the Geist release archive and extract `Geist-Regular.ttf`."""
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"[skip] {dest.relative_to(ROOT_DIR)} ({dest.stat().st_size:,} bytes)")
        return

    zip_path = dest.parent / "geist-font-v1.10.0.zip"
    tmp_ttf = dest.with_suffix(".ttf.part")
    try:
        print(f"[fetch] Geist-Regular.ttf <- {GEIST_ZIP_URL}")
        download_file(GEIST_ZIP_URL, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            members = zf.namelist()
            member = GEIST_ZIP_MEMBER if GEIST_ZIP_MEMBER in members else None
            if member is None:
                matches = [m for m in members if m.endswith("/Geist-Regular.ttf") or m == "Geist-Regular.ttf"]
                if not matches:
                    raise FileNotFoundError(
                        f"Could not find {GEIST_ZIP_MEMBER} in {zip_path.name}"
                    )
                member = matches[0]
            with zf.open(member) as src, tmp_ttf.open("wb") as out:
                shutil.copyfileobj(src, out)
        if tmp_ttf.stat().st_size == 0:
            raise RuntimeError("Extracted Geist-Regular.ttf is empty")
        tmp_ttf.replace(dest)
        print(f"[ok]   {dest.relative_to(ROOT_DIR)} ({dest.stat().st_size:,} bytes)")
    finally:
        if tmp_ttf.exists():
            tmp_ttf.unlink()
        if zip_path.exists():
            zip_path.unlink()


def fetch_direct_asset(filename: str, url: str, description: str, force: bool = False) -> None:
    """Download a single direct asset into `RAW_DIR` if missing or forced."""
    dest = RAW_DIR / filename
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"[skip] {dest.relative_to(ROOT_DIR)} ({dest.stat().st_size:,} bytes)")
        return
    print(f"[fetch] {filename} ({description}) <- {url}")
    download_file(url, dest)
    print(f"[ok]   {dest.relative_to(ROOT_DIR)} ({dest.stat().st_size:,} bytes)")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch upstream raw assets for Muet Sans into data/raw/."
    )
    parser.add_argument(
        "--skip-eval",
        action="store_true",
        help="Skip downloading Lexique383.tsv (independent evaluation benchmark only).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download assets even if they already exist and are non-empty.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    fetch_geist_ttf(RAW_DIR / "Geist-Regular.ttf", force=args.force)
    for filename, url, desc in DIRECT_ASSETS:
        fetch_direct_asset(filename, url, desc, force=args.force)

    if args.skip_eval:
        print("[skip] Lexique383.tsv (--skip-eval)")
    else:
        filename, url, desc = EVAL_ASSET
        fetch_direct_asset(filename, url, desc, force=args.force)

    return 0


if __name__ == "__main__":
    sys.exit(main())
