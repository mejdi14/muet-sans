# Muet Sans — Development Roadmap

| Phase | Milestone | Status | Verification |
| --- | --- | --- | --- |
| 1 | Technical research, licensing audit & base font selection | Done | `docs/RESEARCH.md`, `docs/ARCHITECTURE.md` |
| 2 | Minimal OpenType PoC (`GSUB` + `COLR` v0 + `CPAL` v1 + `GPOS`) | Pending | `hb-shape` + `hb-view` visual check + binary validity |
| 3 | Upstream French data ingestion & linguistic oracle (`ipa-dict`, `readapt`, `Lexique383`) | Pending | Oracle alignment script & gold test set |
| 4 | Silent-letter rule engine, dictionary exception mining & liaison rules | Pending | Automated rule generator + lookup budget check |
| 5 | Reproducible TTF & WOFF2 font build pipeline | Pending | `scripts/build_font.py` -> `dist/MuetSans-Regular.{ttf,woff2}` |
| 6 | Automated HarfBuzz linguistic evaluation & iterative accuracy refinement | Pending | Precision/recall/F1 on curated gold suite + independent Lexique383 benchmark |
| 7 | Font-size, GPOS kerning, and shaping performance optimization | Pending | Benchmark shaping speed, WOFF2 size, 0 px layout shift |
| 8 | Cross-browser & live-typing compatibility verification (Chrome & WebKit/Safari) | Pending | Real headless browser renders, pixel color probes, `<textarea>` keystroke test |
| 9 | Interactive typography-focused showcase website (`site/`) | Pending | Live editable demo using real `.woff2`, themes, downloads, responsive checks |
| 10 | Documentation, README, licenses, and release candidate verification | Pending | Full test suite pass + clean git history |
