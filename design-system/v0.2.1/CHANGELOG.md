# Changelog — CASA MODE — CitlaLiving (provisional) design system

All star assets are conceptual, not approved brand assets.

## v0.2.1 (Dec 2026) — merged into `main` (PR #1, merge commit `49a502e`, project owner approved Dec 3, 2026)
Responds to a second independent review (coordination: ChatGPT; Ergo, who was unavailable during this work, has since resumed as independent technical reviewer).

Changes
- `wireframes.html`: the Home desktop grid with three displayed items used a 4-column class (`g4`); it now uses `g3`. Rendered check in Chromium: Home grid = 3 columns for 3 items; no horizontal overflow at 1280 px and 390 px.
- `svg/star-paths.json`: single source of truth for the four star variants (viewBox, paths, colors, labels).
- `tools/make_svgs.py`: generates `svg/clean-source/*.svg` and `SHA256SUMS` from the JSON. Output verified against the JSON (viewBox, path, fill, aria-label, title) and contains no metadata.
- `svg/concept/`: the v0.2 conceptual originals, byte-identical to v0.2 (they carry the C2PA block). Not overwritten.
- `tools/strip_svg_metadata.py`: kept but demoted to last resort (in-place, removes provenance). Not part of the workflow.
- `tools/motion-check.sh`: preliminary audit helper that lists motion constructs for manual review. It is not proof of compliance: JS animation, third-party apps and real browser/OS behavior need separate review.
- `tokens.css`: reduced-motion rules preserved (`--dur:0ms` plus the safety-net block).
- `design-system.md`: section 10 rewritten (source of truth, concept vs clean-source); section 6e reduced motion; grid rule (3 columns under 8 products; home row 3 = 3 columns, 4 = 2x2, 5 = 3+2).

Changes after Ergo's first-pass review (static review; see `../../audit/ergo-v0.2.1/REVIEW_1_RESPONSE.md`)
- M1: `tools/make_svgs.py` now serializes once to UTF-8 bytes, writes in binary and hashes exactly those bytes (LF on every OS), reads the JSON as UTF-8 and XML-escapes values. `.gitattributes` pins LF for `svg/clean-source/*`. Output is byte-identical to before (same four hashes). Verified on Linux only (Windows/macOS not verified; see design-system.md section 10 for the minimum Windows evidence).
- M2: `--line` documented as decorative (about 1.51:1 on ivory); design-system.md 6b now requires a control-border token (3:1) before forms. No token was added yet.
- B1: README (root and v0.2.1), CHANGELOG now labelled v0.2.1 as a candidate pending approval (relabelled as merged after PR #1).
- B2: `../v0.1/`, `../v0.2/` paths; the historical strip-metadata instruction in `AUDIT_RESPONSE.md` is marked superseded.
- B3: grid/orphan rule rewritten for 6/7 products and mobile; technical criterion accepted by the independent reviewer (Dec 3, 2026); it is not an approval of the PR, and the project owner's confirmation of the rule is not recorded here. Criterion: the criterion that the mobile two-column card is an intentional wide card (defined aspect ratio and crop, logical reading order).
- B4: `motion-check.sh` and design-system.md 6e state the script's limits and that it always exits 0.

Documentation corrections (after review)
- `AUDIT_RESPONSE.md` and `design-system.md` now point to the real repository layout (`../v0.1/`, `svg/...`) instead of the sandbox folder name `casa-mode-design-system_v0.1` and a root-level `star-concept.svg`.
- The historical files `../v0.2/AUDIT_RESPONSE.md` and `../v0.2/design-system.md` still mention `casa-mode-design-system_v0.1` / `casa-mode-design-system`. They were left unchanged on purpose (historical versions); that name was the sandbox folder for v0.1 and corresponds to `design-system/v0.1/` in this repository.

Observed
- In the re-created environment the previously clean SVGs were found with a C2PA manifest again (about 8 KB, hashes not matching `SHA256SUMS`). They were regenerated with `make_svgs.py`; the hashes then matched the recorded ones exactly. `SHA256SUMS` uses bare filenames relative to `svg/clean-source/`, so verify from inside that folder. From the repository root: `(cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)`.

Not done / not tested
- No screen-reader, assistive-technology, real-device or OS reduced-motion testing. `motion-check.sh` on this folder found only the reduced-motion safety net in `tokens.css`; there is no theme yet, so nothing else could be checked.
- Fonts not loaded in the sandbox (fallback stacks only).

## v0.2 (Dec 2026)
See `AUDIT_RESPONSE.md`. Dark-surface role pairs, focus colors, states, accessibility criteria, star variants. Preserved unchanged in `../v0.2/`.

## v0.1 (Dec 2026)
First version. Preserved unchanged in `../v0.1/`.
