# CASA MODE — CitlaLiving (provisional): visual system (lightweight)

Status: working draft v0.2.1 (v0.1 and v0.2 are preserved unchanged next to it), prepared by Claude, Dec 2026. v0.2 responds to Ergo's independent review; see `AUDIT_RESPONSE.md`. Conceptual, not final brand assets. The brand name and the star are provisional and replaceable. No products, prices, reviews, suppliers or policies appear here; the real store shows only confirmed data.

Files in this folder: `tokens.css` (all tokens and the holiday layer), `svg/` (`star-paths.json`, `concept/`, `clean-source/`: placeholder star symbols), `tools/` (helper scripts), `wireframes.html` (low-fidelity wireframes), `CHANGELOG.md`, `AUDIT_RESPONSE.md`, this document.

## 1. Principles
1. Editorial home brand, not a marketplace: few products, strong photography, calm layout.
2. Warm minimalism: generous space, restrained shapes, no decoration that does not help the shopper.
3. Evidence over adjectives: materials, dimensions, finish and care are shown as facts. An empty field is hidden, never filled with placeholder text, in the real store.
4. One identity, flexible atmosphere: categories and seasons change photography and a few tokens, never the layout system.
5. Accessible and mobile-first. Usability beats effects.

## 2. Naming and replaceability
- Documents use: `CASA MODE — CitlaLiving (provisional)`. `MODO CASA` is legacy file naming only.
- In templates the brand name is read from the store name setting and the logo asset, so replacing it does not require rebuilding templates. Beyond templates, a real rename also touches: page titles, metadata and structured data; transactional emails; legal texts; social profiles and domain; packaging; customer support scripts. These are not template work but must be budgeted before adopting or changing the name.
- The logo is an asset slot (SVG). The star is defined once, in `svg/star-paths.json` (conceptual originals: `svg/concept/star-concept.svg`), used for favicon, divider and packaging concept.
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
- Product grids: 2 columns on mobile, 3 on tablet, up to 4 on desktop only when the list has 8 or more products; fewer than 8 products use 3 columns. Home featured row on desktop (3–5 validated products): 3 products = 3 columns; 4 products = 2×2; 5 products = 3 + 2 (no orphan). Technical criterion accepted by the independent reviewer (Dec 3, 2026; not a PR approval; project owner confirmation pending) for the other cases: the no-orphan rule applies only to the desktop Home featured row (3, 2×2 or 3 + 2); collection grids may end with an incomplete last row (for example 7 products in 3 columns = 3 + 3 + 1), left-aligned and never stretched; on mobile (2 columns) an odd final card spans both columns instead of sitting alone, so 3 or 5 featured products do not leave a lone half-width card. Implementation criterion: that two-column mobile card is an intentional wide card, not a stretched image: it keeps a defined aspect ratio and crop and keeps the logical reading order. The wireframes show the desktop Home row only and are not changed for this.
- Header: compact on mobile (menu, logo, search, cart); navigation lists only categories that have real products.
- Hero: image first on mobile, headline and one primary action. No auto-rotating carousels.
- Filters and sort: sticky bar on mobile that opens a full-screen drawer; sidebar only on desktop when a collection has more than about 12 products.
- Product page on mobile: swipeable gallery, key facts above the fold, sticky add-to-cart bar.
- Cart: page or drawer; checkout itself is hosted by Shopify and is only brand-styled.

## 6b. Interaction and accessibility criteria
Required before any component is built in a theme:
- Drawers (mobile menu, filters, cart): focus moves into the drawer on open and is contained there; Escape closes; focus returns to the control that opened it; background is inert; the close control has an accessible name.
- Gallery: usable without swipe gestures (previous/next buttons, thumbnail buttons); current image position announced (for example "image 2 of 5"); every image has alt text describing the product, never "image".
- Accordions: native `details`/`summary` or a `button` with `aria-expanded`; open and close by keyboard.
- All clickable controls are real `button` or `a` elements. Icon-only controls (search, cart, close, quantity plus/minus) have accessible names; the cart count is announced when it changes.
- Forms: visible labels (not placeholder-only), errors in text next to the field and summarized at the top, announced to assistive technology; never color alone.
- Focus: every interactive element has a visible focus indicator with at least 3:1 contrast against adjacent colors. Use `--focus` (ink on light surfaces) and the `.surface-dark` roles (champagne on dark surfaces). Measured in a browser: focus on ivory 5.76:1, on sand 4.72:1, on dark brown 7.72:1, on holiday green 5.55:1.
- Control boundaries (WCAG 1.4.11 non-text contrast): `--line` (sand-deep `#D9C9B1`, about 1.51:1 on ivory and 1.62:1 on white) is decorative only. It must not be the only visual cue that identifies an input, select, checkbox, radio or similar control. Blocking requirement: before any form is designed, add a control-border token (or another visual cue) that reaches at least 3:1 against adjacent colors, and verify it in every state (default, hover, focus, error, disabled). Not yet defined.
- Touch targets at least 44 px in production (the 34 px buttons in the wireframes are low-fidelity only and must not be copied).
- Testing before launch: keyboard-only pass, screen reader pass on key flows, zoom to 200%, reduced motion. Not yet done: nothing here has been tested with real assistive technology.

## 6c. Dark surfaces
Dark sections use the paired roles `--surface-dark-bg/-text/-heading/-muted/-accent/-focus` through the `.surface-dark` class (`.on-dark` is kept as an alias). The holiday layer changes only these paired roles; `--surface-alt` stays light, so a component can never combine light-surface text with a dark background. Measured contrast on dark surfaces (browser-computed):
| Role | Base (deep brown) | Holiday (deep green) |
|---|---|---|
| Body text | 14.50:1 | 10.42:1 |
| Heading | 17.17:1 | 12.34:1 |
| Muted text | 10.58:1 | 7.61:1 |
| Button text on button | 14.50:1 | 10.42:1 |
| Focus outline | 7.72:1 | 5.55:1 |

## 6d. States and behavior rules
Wireframes for the most important states are in `wireframes.html` (section "States"). Rules for all of them:
1. Mobile menu open: full-height panel; lists only categories with real products; search, account/cart links and close control reachable by keyboard.
2. Filter and sort drawer: full-screen on mobile with a visible result count and one clear apply action; "clear all" available; no filters shown when a collection is small.
3. Search: results grouped by product; a no-results state states what was searched, offers to check spelling and links to real collections, never to empty ones.
4. Empty cart: short message and links to real collections; no promotional filler.
5. Unavailable variant: shown as unavailable with text (not color alone), cannot be added, and the add-to-cart button explains why. A product with no available variants says so; back-in-stock notification only if it is actually configured.
6. Form errors: described in 6b.
7. 404: simple message with search and links to real collections.
8. Policy and contact pages: plain long-form text template with a real contact route; published only when the policies are real and confirmed.
9. Status colors (error, success, warning) are not defined yet: add them when forms are designed, each tested for contrast and never used alone.

## 6e. Reduced motion (rules for the future implementation)
Implemented so far: `tokens.css` sets `--dur:0ms` and adds a global override under `prefers-reduced-motion: reduce` that neutralizes any CSS transition, animation and smooth scrolling. Rules the eventual theme must follow:
1. Every CSS transition uses `var(--dur)` and `var(--ease)`; every `@keyframes` animation is declared inside `@media (prefers-reduced-motion:no-preference)` or has a static equivalent.
2. Smooth scrolling (`scroll-behavior:smooth`) is declared only inside `@media (prefers-reduced-motion:no-preference)`.
3. JavaScript animations (drawer slides, gallery, `Element.animate`, `requestAnimationFrame`, timers) must read `window.matchMedia('(prefers-reduced-motion: reduce)')` and react to changes.
4. No autoplaying video, auto-rotating carousels, marquees or parallax. Essential information never depends on motion.
5. Third-party apps and widgets (reviews, chat, popups) must be checked individually; they can ignore the CSS safety net.
6. Checking: run `tools/motion-check.sh` on the theme before launch (a preliminary, line-based grep helper that lists transition, animation, keyframe, autoplay and timer constructs for manual review). Known limits: it filters whole lines, so a line that also contains `prefers-reduced-motion` or `!important` can hide other constructs on the same line; a minified line with several transitions passes if it contains one `var(--dur)`; it always exits 0 and must not be used as a CI gate. If this is ever automated, use a real CSS/JS parser. Then test with the operating-system reduced-motion setting on real devices.
What has actually been tested: only the token file and a synthetic test page in Chromium with reduced motion emulated (see `CHANGELOG.md`). The theme does not exist yet, so conformance of an eventual implementation is unverified.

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
The star is a placeholder concept, not a final or culturally exclusive symbol: eight points, four long and four short. The simpler overlapping-squares eight-point star is deliberately avoided because it closely resembles established religious and cultural symbols.
- Legibility (browser render at 16, 24, 32 and 48 px): reads as a small sparkle from about 24–32 px upward; at 16 px the long points thin out and the diagonals nearly vanish. The small-size variant (thicker arms) reads more clearly at 16 px but is still tiny. Neither has been validated for brand use.
- Files in this version: `svg/concept/` holds the conceptual versions exactly as delivered in v0.2 (they carry the Content Credentials block described below). `svg/clean-source/` holds production-source SVGs recreated from the paths documented here, with no metadata, plus `SHA256SUMS`. `svg/star-paths.json` holds the same paths and `tools/make_svgs.py` regenerates the clean files.
- Documented paths (`viewBox 0 0 100 100`, single path, fill set per file):
  - Main path: `M50.0 4.0 L54.2 39.8 L71.2 28.8 L60.2 45.8 L96.0 50.0 L60.2 54.2 L71.2 71.2 L54.2 60.2 L50.0 96.0 L45.8 60.2 L28.8 71.2 L39.8 54.2 L4.0 50.0 L39.8 45.8 L28.8 28.8 L45.8 39.8Z`
  - Small-size path: `M50.0 4.0 L57.3 32.4 L75.5 24.5 L67.6 42.7 L96.0 50.0 L67.6 57.3 L75.5 75.5 L57.3 67.6 L50.0 96.0 L42.7 67.6 L24.5 75.5 L32.4 57.3 L4.0 50.0 L32.4 42.7 L24.5 24.5 L42.7 32.4Z`
- Content Credentials, verified by decoding the manifest in the delivered files: the delivered SVGs contain a C2PA manifest whose signer is "Anthropic Claude Content Signing" (Anthropic, PBC; "Anthropic Content Credentials Root CA") and whose statement reads "Claude provided this file at the request of a user and may have created or modified the file contents." The scripts that created the files wrote plain SVG (the first file was 409 bytes), and the same files were about 8 KB with the manifest when re-read in a later turn, so the block was applied by Anthropic's delivery process, not by the generator code. Not established: exactly when signing happens. A same-turn test (two identical plain test files, one presented, both re-hashed immediately) showed no immediate change in either. Because delivered files may be re-signed, use `svg/clean-source/SHA256SUMS` to detect it: a different hash or any `<metadata>` block means the file was modified. The manifest is provenance information about the file, not a brand-rights statement. Single source of truth: `svg/star-paths.json`. Platform scope of the checksum workflow: generation and verification were run on Linux only. Windows and macOS are unverified; do not claim cross-platform reproducibility. If it is claimed, minimum Windows evidence is: fresh clone, regenerate with `make_svgs.py`, verify `SHA256SUMS`, confirm `git status` shows no changes, and record the Python version, OS and `core.autocrlf` setting (macOS only if declared supported). Clean SVGs are regenerated from it with `tools/make_svgs.py` (never edited by hand and never produced by stripping delivered files). `tools/strip_svg_metadata.py` is a last-resort tool, not part of the workflow: it edits files in place and removes provenance. All star assets are conceptual, not approved brand assets. Observed in this environment: after the environment was re-created, the previously clean SVGs were found again with the manifest (8 KB, hashes not matching `SHA256SUMS`) and had to be regenerated, so always verify before committing or using them. `SHA256SUMS` lists bare filenames relative to `svg/clean-source/`, so run the check from inside that folder. From the repository root: `(cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)`.
- Before adoption: trademark search, review of similar marks and cultural meanings, and tests at favicon, embossing and packaging sizes.

## 11. Rules that prevent invented information
- No product, price, review, rating, certification, stock level, delivery promise or policy is shown unless it is confirmed and stored in the real data.
- Placeholders exist only in prototypes and wireframes and are visibly labeled.
- Components hide empty fields rather than showing "N/A" or filler.
- Public navigation only lists collections that contain real products.

## 12. For independent review (Ergo / ChatGPT)
Suggested audit checklist: contrast table and token use (no raw colors in components); responsive rules; accessibility basics (focus, alt text, headings, reduced motion); that no component can display invented data; that the name and star are replaceable; that the holiday layer swaps only roles. Please keep findings, recommendations and changes actually made separate, and do not edit these files during an audit unless authorized.

## 12b. Review status
v0.1 was reviewed by Ergo (code review only). v0.2 was reviewed independently by another reviewer; its findings are answered in `CHANGELOG.md` (v0.2.1). Ergo has resumed its role as independent technical reviewer; ChatGPT continues to handle strategy and coordination. Responsibilities are unchanged. Nothing has been tested with assistive technology.

## 13. Open decisions
1. Font pair (Fraunces + Manrope proposed, not final).
2. Final palette values (current hex values are proposals).
3. Star: adopt, adjust or drop, after trademark and cultural review.
4. Photography approach for selected products (supplier images vs samples), which interacts with the no-upfront-inventory model.
5. Whether public navigation starts with three or four collections, depending on which 3–5 products pass validation.
