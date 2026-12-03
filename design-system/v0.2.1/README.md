# CASA MODE — CitlaLiving (provisional): lightweight design system

Prepared by Claude (lead developer), Dec 2026. Version: v0.2.1, merged into `main` via PR #1 (merge commit `49a502e`) with the project owner's approval, as working documentation (not a theme, not certified for accessibility or Shopify readiness). Previous versions are preserved unchanged: v0.1 in `../v0.1/` and v0.2 in `../v0.2/` (see `CHANGELOG.md`). This folder contains the visual system and low-fidelity wireframes only. It is not the v6 store and not a Shopify theme.

## Current direction (source: project owner's latest decisions; prevails over older files)
- Names: **CASA MODE** is the internal project name. **CitlaLiving** is a provisional, replaceable commercial brand, not approved or legally cleared. **MODO CASA** is legacy file naming only. No domain or public brand email yet.
- Market: US only, English, USD, Shopify (not yet created). Operated from Mexico, dropshipping, no own inventory.
- Launch target: 3–5 fully validated products. The 15–20 researched products are a comparison universe, not a publishing obligation.
- Public navigation lists only categories with real products. Internal research families: lighting, furniture, storage and organization, kitchen and dining, bathroom, decor. Textiles appear as a collection/tag only with enough assortment.
- Being named in research does not approve a supplier or brand. Nothing is assumed about dropshipping from Mexico, US warehouses or fulfillment terms.
- Priority now: operational validation. v6 with real content waits until the 3–5 chosen products have validated costs, supplier terms, information and samples.
- Brand story: CITLALI is documented as a Nahuatl form meaning "star". No claim that CITLA means star or is a confirmed abbreviation.

## Contents
| File | What it is |
|---|---|
| `design-system.md` | Principles, palette with computed contrast, typography, shape, responsive rules, 17 reusable components, photography direction, holiday layer, star notes, rules against invented data, review checklist, open decisions |
| `tokens.css` | All design tokens, semantic roles, and the reversible holiday layer (`data-theme="holiday"`) |
| `svg/star-paths.json` | Single source of truth for the four conceptual star variants |
| `svg/clean-source/` | SVGs generated from the JSON (no metadata) + `SHA256SUMS`. Verify from the repository root with `(cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)` |
| `svg/concept/` | v0.2 conceptual originals, kept as delivered (carry a C2PA block) |
| `tools/` | `make_svgs.py` (generator), `motion-check.sh` (preliminary audit helper, not proof of compliance), `strip_svg_metadata.py` (last resort, not part of the workflow) |
| `CHANGELOG.md` | What changed per version, what was and was not tested |
| `AUDIT_RESPONSE.md` | Ergo's v0.1 review, verified point by point, with decisions and changes |
| `wireframes.html` | Low-fidelity wireframes: Home, Collection, Product page, Cart (desktop and mobile) plus six key mobile states, with numbered rules. Static, no JavaScript |

## What is deliberately not here
No products, prices, reviews, ratings, certifications, stock, delivery promises, policies or supplier information. No collection pages for empty categories. No full navigable store and no Shopify theme.

## Division of work and review
- Claude: design and development of the site; documents decisions and changes.
- Ergo: independent technical review. Suggested checks are listed in section 12 of `design-system.md`. During an audit, please distinguish findings, recommendations and changes actually made, and do not edit these files unless authorized.
- ChatGPT: strategy, sourcing and product validation, and coordination.

## Change log
- v0.2.1 (Dec 2026): Home wireframe grid fixed (g4 to g3); clean SVGs generated from `svg/star-paths.json`; reduced-motion rules kept; `motion-check.sh` added as a preliminary tool. Details in `CHANGELOG.md`.
- v0.2 (Dec 2026): responds to Ergo's review (see `AUDIT_RESPONSE.md`). Dark-surface role pairs and focus fix in `tokens.css`; holiday layer no longer darkens `--surface-alt`; accessibility criteria, states and name-replacement scope added to the documentation; wireframe states added; star variants and legibility test. v0.1 preserved in `../v0.1/`.
- v0.1 (Dec 2026): first version of all four files. Created by Claude. Nothing earlier was modified or deleted (v4, the v5 board and the sourcing workbook are untouched).

## Known limits
- Hex values and the font pair are proposals. Fonts could not be loaded in Claude's sandbox, so only the fallback stacks were visually checked.
- Wireframes were checked for horizontal overflow only (desktop and 390 px). Ergo reviewed the code of v0.1, not a rendering.
- Nothing has been tested with a screen reader or on real devices.
- This interface appears to add a provenance (C2PA) block to delivered SVG files; see design-system.md section 10.
- The star has had no trademark, cultural or favicon testing.
