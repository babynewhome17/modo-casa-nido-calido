# 01 — Project context and review instructions

## Situation (please read before judging anything)
- **CASA MODE is still in development. It is not an operating store.**
- **The Shopify store has not been created.** No theme, no checkout, no domain, no public brand email.
- **Product research is still pending.** 15–20 candidate products must still be studied and evaluated; only **3–5** that meet the owner's criteria (quality, supplier, costs, logistics, viability) will be selected for launch. Nothing about products, suppliers, prices, stock, shipping times, reviews, certifications or policies has been validated, and none appears in these files except as clearly marked placeholders.
- **The current commercial priority is product and supplier validation, not building the final Shopify theme.** Do not penalise v0.2.1 for lacking store features; do penalise it if its text suggests the store or any product is finished.
- **CitlaLiving is a provisional brand name** with no approval and no legal clearance. CASA MODE is the internal project name; MODO CASA is legacy file naming only. The eight-point star is a conceptual graphic, not an approved brand asset.
- **v0.2.1 is a visual-system and wireframe candidate**, not a functional implementation of the store. Market: US only, English, USD, operated from Mexico, dropshipping, Shopify planned.
- Earlier prototypes (v3, v4, v5 board) and the sourcing workbook exist in the repository and are **not** part of this review and were not modified.

## Roles (unchanged)
- **Claude**: lead developer; builds and documents.
- **Ergo**: independent technical reviewer and auditor (you). Not the lead developer; you do not modify files or approve major project decisions.
- **ChatGPT**: strategy, research and coordination, plus independent review.
- **Project owner**: final decisions, including whether PR #1 is merged.

## What changed in v0.2.1 (scope of your review)
1. `wireframes.html`: Home desktop grid used a 4-column class for 3 items; now 3 columns.
2. `svg/star-paths.json` is the single source for four conceptual star variants; `tools/make_svgs.py` generates `svg/clean-source/*.svg` and `SHA256SUMS`; `svg/concept/` keeps the v0.2 originals; `tools/strip_svg_metadata.py` is demoted to last resort.
3. `tokens.css` keeps the reduced-motion rules (`--dur:0ms` plus a safety-net block); `tools/motion-check.sh` is a preliminary audit helper, not proof of compliance.
4. Documentation: `design-system.md` (star section, reduced motion section 6e, grid rule), `CHANGELOG.md`, `README.md`, `AUDIT_RESPONSE.md` path fixes, `SHA256SUMS` verification command documented to work from the repository root.
5. Repository: root `README.md` and `CONTEXTO.md` updated (v0.2.1 is a candidate on its branch, not merged; Ergo resumed as reviewer).
6. v0.1 and v0.2 are preserved as separate historical folders (`design-system/v0.1/`, `design-system/v0.2/`).

## Known limitations and points needing your technical judgement
- Content Credentials (C2PA): files written to the Claude delivery location acquire an Anthropic-signed manifest after the tool call ends (observed twice, ~362 bytes → ~8 KB). The repository copies were generated and committed inside the repo clone and are clean. Judge whether the documented mitigation (regenerate + checksum) is adequate, and whether the explanation in design-system.md section 10 is accurate and appropriately hedged (exact signing time/mechanism is not established).
- `SHA256SUMS` uses bare filenames relative to `svg/clean-source/`; the documented command is `(cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)`. Is this the clearest convention?
- No SHA-256 values for v0.2 were recorded at delivery; its integrity evidence is weaker than v0.1's (see 02 A3).
- Reduced-motion: is a global `!important` safety net at 0.01 ms the right approach (versus 0)? Does `animation-iteration-count:1` risk anything (e.g. JS that waits on `animationend`)? Is `scroll-behavior:auto` sufficient?
- Contrast, focus and dark-surface rules are documented in design-system.md (sections 6b–6d), computed earlier but not recomputed for this package. Please verify the pairs you consider important.
- Fonts are proposals (no font files, licences or loading strategy). Hex values are proposals.
- Wireframe responsiveness was only checked for horizontal overflow and grid columns in Chromium at 1280/768/390 px.
- The star's legibility at 16 px and cultural/trademark suitability are unverified.
- `motion-check.sh` uses grep heuristics; evaluate its false positives/negatives.

## Instructions for the review
Please:
1. Review specifically the v0.2.1 changes (start with `03b_diff_v0.2_to_v0.2.1.diff`, then the full files).
2. Check technical and documentary consistency (do documents agree with files, paths, commands and with each other? any claim that is not supported by `02_test_evidence.md`?).
3. Evaluate accessibility, responsive design and reduced motion against what is actually in the files.
4. Identify errors, risks and missing tests.
5. Classify every observation as **Critical / High / Medium / Low**.
6. Separate clearly: **(a) verified findings** (you checked it in the files or by running something), **(b) recommendations** (judgement, not defects), **(c) items you could not verify** (say why).
7. Do **not** propose a general redesign. Do **not** modify any file. Do not treat missing store features, products, suppliers or logistics as defects of v0.2.1.
8. End with one conclusion: **Approved**, **Approved with observations**, or **Requires corrections**.

## Suggested report format
```
Conclusion: <Approved | Approved with observations | Requires corrections>
A. Verified findings   — ID, severity, file/line, evidence, suggested fix
B. Recommendations     — ID, severity, rationale
C. Not verified        — what, why, what would be needed
D. Documentation vs evidence mismatches (if any)
```
