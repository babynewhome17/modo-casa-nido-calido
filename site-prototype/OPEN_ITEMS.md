# Open items and verification register — page prototype v0.1

Status as of Dec 3, 2026. The project owner approved moving the prototype to the detailed visual review under the conditions below. **That approval is not an accessibility certification, not final design approval and not Shopify readiness.** The visual direction is preserved; nothing here has been merged yet (PR #3 is open and the merge decision belongs to the project owner).

## Conditions set by the project owner
1. **P-M1 (no-JavaScript behaviour):** resolved by inspection (reviewer's static review of the fix). It **stays unverified** until the JavaScript-enabled and JavaScript-disabled tests are executed independently. For the record: the implementation ran its own JS-off and JS-on checks in Chromium on Linux (listed in `README.md` and `audit/ergo-site-prototype-v0.1/REVIEW_1_RESPONSE.md`); nobody else has executed them, and no other browser or device has.
2. **P-M2 (mobile menu):** **open.** The menu is a non-modal disclosure (`<details>`), not a drawer. The drawer requirements (design-system.md 6b/6d: full-height panel, focus containment, inert background, focus return, Escape, distinct close control) are not implemented and not verified, and must not be marked completed.
3. **M2 (control borders):** **blocker before designing real forms.** The required contrast checks are not done (see list below).
4. This approval does not certify accessibility, approve the final design or indicate readiness for Shopify.

## Register
| ID | Item | Status | What closes it |
|---|---|---|---|
| P-M1 | No-JS behaviour (sticky Add to cart tied to the form, JS-only controls hidden, README claim narrowed) | Resolved by inspection; **unverified independently** | Independent execution of the JS-on and JS-off tests (script: `audit/ergo-site-prototype-v0.1/evidence_scripts/func2.js`) |
| P-M2 | Mobile menu is a disclosure, not a drawer | **Open**; documented | Either keep the disclosure and record the decision, or build the drawer and verify focus containment, inert background, focus return, Escape and a close control with keyboard and screen reader |
| M2 | Control-border token (3:1) | **Blocking before real forms** | Define a control-border token (or another visual cue); verify at least 3:1 against adjacent colors in default, hover, focus, error and disabled states for input, select, checkbox, radio, quantity and variant controls; verify the focus indicator (3:1) on every background used; record the ratios computed in the browser. Current stopgap: controls use the text color as border; not a verified solution |
| P-B1 | Selected variant shows a check mark as well as color | Corrected; static inspection completed by the reviewer; independent visual check pending | Independent rendered visual check |
| P-B2 | Search, Remove, Checkout are `aria-disabled` buttons that do nothing | Corrected; static inspection completed by the reviewer; screen-reader verification pending | Screen-reader pass to confirm the names read as unavailable |
| P-B3 | Gallery strip has `role="region"` | Corrected; static inspection completed by the reviewer; screen-reader verification pending | Screen-reader pass |
| M1 | Checksum workflow for star SVGs | Correction accepted by the reviewer by static inspection; generation and verification on Linux were run and reported by the implementation, with no independent execution. Windows and macOS not verified | Windows (fresh clone, regenerate, verify, clean `git status`, record Python/OS/`core.autocrlf`); macOS only if declared supported |
| A11Y | Accessibility testing | **Not done** | Screen reader pass on key flows, keyboard-only pass on devices, zoom to 200% and 400%, text-spacing override, other browsers (Safari, Firefox), real devices |
| MOTION | Reduced motion on a real page | Emulated in Chromium only | Test with the OS setting on real devices |
| FONTS | Fraunces and Manrope | Proposals; licences and self-hosting undecided | Owner decision; if kept, host and license them |
| BRAND | Name CitlaLiving, "CASA MODE" placeholder, star, headline "Fewer things, chosen well." | Provisional / conceptual / unapproved | Naming and trademark clearance; star testing at favicon size; copy approval |
| COPY | Placeholder text, empty image slots | Placeholder | Real, verified content and original photography |
| SCOPE | Search, filters, account, pagination, 404, policy and contact pages | Not built | Decide when needed; none before product validation |
| BIZ | 15–20 candidate products narrowed to 3–5; supplier, cost, logistics validation | **Pending; current business priority** | Operational validation per the sourcing workbook |
| SHOP | Shopify store and theme | **Not started** | Only after product validation and owner approval |

## Detailed visual review: what to look at (for the project owner)
Review each page at desktop, tablet and phone widths in the preview. Decide, per page, keep or adjust; nothing below has been decided.
- **Home:** header proportions and wordmark; hero image ratio (4:5 on phone, 5:4 from tablet up); headline and eyebrow; spacing between sections; whether the collection tiles and the three-product row feel balanced; the brand block and star divider; footer tone.
- **Collection:** card size and spacing; whether three columns from tablet up is right; the wide last card on phone; the sort control placement; how the page reads with fewer or more products.
- **Product:** gallery proportions and the number-button navigation; price and variant block; the dashed optional blocks (these are prototype-only and vanish when empty); accordion defaults; the sticky add-to-cart bar on phone and tablet.
- **Cart:** line layout, summary wording ("Calculated at checkout"), the disabled Checkout button and its explanation, the empty state.
- **Across pages:** the prototype bar (to be removed in a real build), the disabled-control look (struck-through Search and Remove), type scale, button shape, restraint of ornament.

Record decisions as a short list per page; adjustments are then made without redesigning the whole direction.
