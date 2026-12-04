# Response to Ergo's first-pass review of the page prototype

Ergo's review was static (no scripts, Chromium or measurements run) and found no critical or high findings. Each finding was re-read against the code before changing it. The files `00`–`03` in this folder are a snapshot of commit `1ba0acd`; the follow-up is in the branch history.

| ID | Sev. | Verified in code | Change |
|---|---|---|---|
| P-M1 | Medium | Yes: sticky button was `type="button"` with `onclick=requestSubmit()`; form had a no-op `onsubmit`; gallery anchors worked but the label and `aria-current` stayed stale without JS; README claim too broad. | Form `id="add"`; sticky button `type="submit" form="add"`; `onclick` and `onsubmit` removed; no static `aria-current`; JS-only controls (quantity +/-, position label, cart state switch) hidden without JS via an `html.js` class; README claim rewritten. Tested with JS off and on: both Add to cart buttons reach `cart.html`. |
| P-M2 | Medium (requirement) | Yes: native `<details>`, no focus containment, inert background, focus return or Escape handling. | Documented as a non-modal disclosure whose drawer requirements are not implemented or verified. No drawer built. |
| P-B1 | Low | Yes: checked variant changed only fill and text color. | A check mark is added before the selected variant label; focus style kept. |
| P-B2 | Low | Yes: Search and Remove used `href="#"`; Checkout was a focusable button with no behaviour. | They are now `aria-disabled` buttons that do nothing (tested: no URL change, no navigation), with "not built" in the accessible name or nearby text. |
| P-B3 | Low | Yes: generic `div` with `tabindex` and `aria-label`. | `role="region"` added; label now refers to the numbered buttons. |

Re-tests (Chromium, Linux): no overflow at 320, 360, 390, 768, 1280 px; targets and contrast heuristic: no findings; behaviours listed in `site-prototype/README.md`. A side effect found and fixed: the 320 px rule that hid the header Search link no longer matched after it became a button, which caused a 31 px overflow; it was corrected and re-measured.

Not done: screen reader, other browsers, real devices, Windows/macOS; the M2 3:1 control-border token remains open and blocking before real forms. Status wording: implementation response sent; independent verification of the fixes pending. This is not an approval by Ergo or by the project owner.
