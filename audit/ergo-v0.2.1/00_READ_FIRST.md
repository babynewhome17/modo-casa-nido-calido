# CASA MODE — Independent technical review package: design system v0.2.1 (candidate)

Prepared by Claude (lead developer) for Ergo (independent technical reviewer). Self-contained: you do not need GitHub access.

Source: branch `design-system-v0.2.1` of `babynewhome17/modo-casa-nido-calido`, Pull Request #1 (open, NOT merged; the project owner has final approval). Base: `main` at `8734b9a`.

## Read in this order
1. `00_READ_FIRST.md` (this file)
2. `01_context_and_instructions.md` — project situation, what is and is not built, your review instructions and the report format
3. `02_test_evidence.md` — which checks were executed (with their output) and which were NOT
4. `04a_docs_v0.2.1.md` — design-system.md, CHANGELOG.md, AUDIT_RESPONSE.md, README.md (v0.2.1)
5. `04b_project_files.md` — CONTEXTO.md and root README.md (both changed relative to main)
6. `04c_tokens_and_wireframes.md` — tokens.css and wireframes.html
7. `04d_svg_and_tools.md` — star-paths.json, the four clean SVGs, SHA256SUMS, make_svgs.py, motion-check.sh, strip_svg_metadata.py
8. `03b_diff_v0.2_to_v0.2.1.diff` — the focused diff: what v0.2.1 changed relative to v0.2 (start here for the change review)
9. `03a_full_diff_main_to_branch.diff` — the complete diff main → branch (large; it is mostly the first addition of v0.1, v0.2 and v0.2.1 to the repository)

`evidence_scripts/` holds the exact scripts used for the rendered checks. `MANIFEST.sha256` lists SHA-256 values for every file in this package.

## One-paragraph summary
v0.2.1 is a candidate visual system (tokens, documentation, low-fidelity wireframes, conceptual star assets and two helper tools). It is not a store, not a Shopify theme, and nothing in it is validated commercially. It addresses a second independent review of v0.2 (Home wireframe grid, SVG source of truth, reduced-motion safeguard, documentation consistency).

## Known snapshot caveat
The package was generated from commit `4828cdc` (content) and is committed on the same branch in a later commit. The diffs exclude the `audit/` folder itself.
