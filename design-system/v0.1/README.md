# CASA MODE — CitlaLiving (provisional): lightweight design system

Prepared by Claude (lead developer), Dec 2026. This folder contains the visual system and low-fidelity wireframes only. It is not the v6 store and not a Shopify theme.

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
| `star-concept.svg` | Placeholder eight-point star (four long, four short points). Concept only |
| `wireframes.html` | Low-fidelity wireframes: Home, Collection, Product page, Cart, desktop and mobile, with numbered rules. Open in a browser. Static, no JavaScript |

## What is deliberately not here
No products, prices, reviews, ratings, certifications, stock, delivery promises, policies or supplier information. No collection pages for empty categories. No full navigable store and no Shopify theme.

## Division of work and review
- Claude: design and development of the site; documents decisions and changes.
- Ergo: independent technical review. Suggested checks are listed in section 12 of `design-system.md`. During an audit, please distinguish findings, recommendations and changes actually made, and do not edit these files unless authorized.
- ChatGPT: strategy, sourcing and product validation, and coordination.

## Change log
- v0.1 (Dec 2026): first version of all four files. Created by Claude. Nothing earlier was modified or deleted (v4, the v5 board and the sourcing workbook are untouched).

## Known limits
- Hex values and the font pair are proposals. Fonts could not be loaded in Claude's sandbox, so only the fallback stacks were visually checked.
- Wireframes were checked in a desktop and a narrow viewport for overflow only. They have not been reviewed by Ergo.
- The star has had no trademark, cultural or favicon testing.
