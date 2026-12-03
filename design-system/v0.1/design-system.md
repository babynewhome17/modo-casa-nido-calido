# CASA MODE — CitlaLiving (provisional): visual system (lightweight)

Status: working draft v0.1, prepared by Claude, Dec 2026. Conceptual, not final brand assets. The brand name and the star are provisional and replaceable. No products, prices, reviews, suppliers or policies appear here; the real store shows only confirmed data.

Files in this folder: `tokens.css` (all tokens and the holiday layer), `star-concept.svg` (placeholder symbol), `wireframes.html` (low-fidelity wireframes), this document.

## 1. Principles
1. Editorial home brand, not a marketplace: few products, strong photography, calm layout.
2. Warm minimalism: generous space, restrained shapes, no decoration that does not help the shopper.
3. Evidence over adjectives: materials, dimensions, finish and care are shown as facts. An empty field is hidden, never filled with placeholder text, in the real store.
4. One identity, flexible atmosphere: categories and seasons change photography and a few tokens, never the layout system.
5. Accessible and mobile-first. Usability beats effects.

## 2. Naming and replaceability
- Documents use: `CASA MODE — CitlaLiving (provisional)`. `MODO CASA` is legacy file naming only.
- The brand name appears in the store only through the store name setting, the logo asset and the footer/legal text, so replacing it must not require rebuilding templates.
- The logo is an asset slot (SVG). The star lives in one file (`star-concept.svg`) used for favicon, divider and packaging concept.
- Brand story: CITLALI is documented as a Nahuatl form meaning "star". We do not claim that CITLA means star or is a confirmed abbreviation. Keep it as creative inspiration until there is linguistic evidence. Name, pronunciation, spelling in the US and trademark checks are still pending: no public branding or domain yet.

## 3. Color
Conceptual palette (hex values are proposals): ivory, warm white, sand, taupe, warm brown, champagne. Components use semantic roles (`--bg`, `--text`, `--accent`...), never raw colors.

Contrast check (WCAG, computed):
| Use | Colors | Ratio | Verdict |
|---|---|---|---|
| Body text on page | #3A2B20 on #FAF6EE | 12.60:1 | AA text |
| Headings on page | #241912 on #FAF6EE | 15.93:1 | AA text |
| Secondary text on page | #6B5E52 on #FAF6EE | 5.82:1 | AA text |
| Secondary text on sand surface | #6B5E52 on #EADFCF | 4.77:1 | AA text |
| Champagne on page (graphics/lines only) | #C9AA6B on #FAF6EE | 2.06:1 | FAILS: do not use for text |
| Champagne-ink text on page | #7A5C22 on #FAF6EE | 5.76:1 | AA text |
| Text on primary button | #FAF6EE on #3A2B20 | 12.60:1 | AA text |
| Champagne accent on dark brown | #C9AA6B on #3A2B20 | 6.11:1 | AA text |
| Holiday: text on deep green | #F4EBD9 on #1F3A2D | 10.42:1 | AA text |
| Holiday: champagne accent on deep green | #C9AA6B on #1F3A2D | 5.55:1 | AA text |
| Holiday: text on cream | #3A2B20 on #F4EBD9 | 11.47:1 | AA text |

Usage rules:
- Champagne (#C9AA6B) is decorative: star, hairlines, small icons on dark. It is only 2.06:1 on ivory, so it must not carry text or any boundary a shopper needs to see. When gold text or a meaningful gold boundary is needed on light backgrounds, use `--accent-text` (#7A5C22).
- Primary buttons: brown on ivory text. One primary button per view area.
- Taupe is for secondary text only, not for essential information on sand backgrounds below 16 px.
- Never convey state by color alone (stock, selection): add text or an icon.

## 4. Typography
- Display and brand: Fraunces (soft, contemporary serif; alternative to test: Newsreader). Avoid very high-contrast classical serifs, to keep away from a heavy classical or French feel.
- Interface and body: Manrope (alternative: DM Sans).
- Both load from a font service; fallbacks are defined in `tokens.css` and the layout must work with them. Font licensing and loading approach to be confirmed at theme stage.
- Scale (fluid, mobile-first): display, h1, h2, h3, body 16 px minimum, small 14 px, caption 12 px for non-essential text only.
- Eyebrow: uppercase, wide tracking, small; use sparingly.
- Headings use serif at light/regular weight; prices, buttons and navigation use sans.

## 5. Shape, depth, motion
Radius 2–4 px by default (8 px max for images/drawers); no pills, no arches, no glow, no gradients as decoration, minimal shadow. Hairline 1 px borders in sand-deep. Motion is short (150 ms) and disabled for reduced-motion users.

## 6. Layout and responsive rules
- Mobile-first. Breakpoints: 640 / 960 / 1280 px. Max container 1200 px; side gutters 16 / 24 / 32 px.
- Touch targets at least 44 px. Body text at least 16 px. No horizontal page scroll; wide content scrolls inside its own container.
- Product grids: 2 columns on mobile, 3 on tablet, up to 4 on desktop (3 when fewer than 8 products).
- Header: compact on mobile (menu, logo, search, cart); navigation lists only categories that have real products.
- Hero: image first on mobile, headline and one primary action. No auto-rotating carousels.
- Filters and sort: sticky bar on mobile that opens a full-screen drawer; sidebar only on desktop when a collection has more than about 12 products.
- Product page on mobile: swipeable gallery, key facts above the fold, sticky add-to-cart bar.
- Cart: page or drawer; checkout itself is hosted by Shopify and is only brand-styled.

## 7. Reusable components (Shopify-section friendly)
Each component is generic, takes content from product/collection data, and hides any empty field.
1. Announcement bar (only with a confirmed real message)
2. Header and navigation (only categories with products; search; cart count)
3. Hero (image, headline, one action)
4. Collection tile
5. Product card (image, title, price, optional variant hint; no invented badges, no fake urgency)
6. Product grid
7. Filter and sort bar
8. Product gallery
9. Product info (title, price, variants, quantity, add to cart)
10. Detail accordions (details, materials and care, dimensions, shipping and returns): rendered from real fields only
11. "Why we selected it" block: appears only when verified content exists
12. Reviews: hidden until real reviews exist
13. Related products: hidden under 3 items
14. Cart lines and summary
15. Footer (real policy links only; payment icons only for methods actually enabled)
16. Star divider
17. Badge: informational only (for example "New"); no countdowns, scarcity or percentage-off banners

## 8. Photography direction
The most important element of the brand. Products must look as they are.
- Light: natural, soft, warm; visible shadows; avoid harsh flash and heavy filters.
- Spaces: real, lived-in rooms of ordinary size; warm materials (wood, ceramic, linen); calm composition with space around the product.
- Fidelity: true color and true scale. Do not stretch, over-brighten or add features the product lacks. No artificial or generated product images that promise something the real product cannot offer.
- Five-shot standard per product so items can be compared: (1) lifestyle in a room, (2) clean shot on warm neutral, (3) detail of material, joint or finish, (4) scale with a familiar object or hand, (5) in use. Add a dimensions diagram.
- Consistent crop, aspect ratio (portrait 4:5 for cards) and background per collection.
- Supplier photos: usable only if rights are confirmed in writing and quality meets this standard; otherwise plan original photography of the selected products from samples. Photography consistency is a selection criterion in the scorecard.
- Seasonal imagery follows the same rules, with warmer festive settings.

## 9. Holiday layer (reversible)
Activated by `data-theme="holiday"` on the root element (see `tokens.css`): deep green and cream replace ivory and brown in key roles, champagne stays as the accent, the star stays year-round. Layout, components and navigation do not change. Seasonal products appear through a collection or tag. The layer is removed by deleting the attribute, and the base brand must still look complete without it.

## 10. Star symbol
`star-concept.svg` is an eight-point star with four long and four short points, built to stay legible at 16 px. It is a placeholder concept, not a final or culturally exclusive symbol. The simpler overlapping-squares eight-point star is deliberately avoided because it closely resembles established religious and cultural symbols. Before adoption: trademark search, review of similar marks, and a test at favicon, embossing and packaging sizes.

## 11. Rules that prevent invented information
- No product, price, review, rating, certification, stock level, delivery promise or policy is shown unless it is confirmed and stored in the real data.
- Placeholders exist only in prototypes and wireframes and are visibly labeled.
- Components hide empty fields rather than showing "N/A" or filler.
- Public navigation only lists collections that contain real products.

## 12. For independent review (Ergo / ChatGPT)
Suggested audit checklist: contrast table and token use (no raw colors in components); responsive rules; accessibility basics (focus, alt text, headings, reduced motion); that no component can display invented data; that the name and star are replaceable; that the holiday layer swaps only roles. Please keep findings, recommendations and changes actually made separate, and do not edit these files during an audit unless authorized.

## 13. Open decisions
1. Font pair (Fraunces + Manrope proposed, not final).
2. Final palette values (current hex values are proposals).
3. Star: adopt, adjust or drop, after trademark and cultural review.
4. Photography approach for selected products (supplier images vs samples), which interacts with the no-upfront-inventory model.
5. Whether public navigation starts with three or four collections, depending on which 3–5 products pass validation.
