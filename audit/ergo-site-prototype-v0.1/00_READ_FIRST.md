# CASA MODE — Independent technical review: page prototype v0.1 (candidate)

For Ergo (independent technical reviewer). Self-contained: no GitHub access needed. Source: branch `site-prototype-v0.1`, PR #3 (open, NOT merged). Content generated from commit `1ba0acd`; base `main` at `94b2ec9`.

## Read in this order
1. `00_READ_FIRST.md` (this file: context, scope, instructions)
2. `01_test_evidence.md`: what was executed (with output) and what was not
3. `03_files.md`: exact contents of every file in the branch's `site-prototype/` plus README and CONTEXTO changes
4. `02_diff_main_to_branch.diff`: the full diff main to branch (excluding `audit/`)
5. Optional, visual only: the preview link the project owner can share (tabs Home, Collection, Product, Cart)

## Situation (read before judging)
- CASA MODE is in development. It is **not an operating store**. The **Shopify store has not been created** and no theme is being built.
- The study of 15–20 candidate products and the selection of only 3–5 that meet the owner's criteria (quality, supplier, costs, logistics, viability) is still pending and is the current business priority. **Nothing here is validated commercially.**
- CitlaLiving is a provisional name without approval or legal clearance; "CASA MODE" appears only as a replaceable placeholder. The star is conceptual. The headline "Fewer things, chosen well." is provisional copy carried over from the v4 prototype.
- This branch is a **layout and styling prototype with placeholder content** built on the visual direction the owner liked in the preview. It uses the merged design system v0.2.1 tokens (linked, not modified). The owner will review pages in detail before anything is considered final.
- Roles: Claude is lead developer; Ergo is independent technical reviewer (does not modify files or approve major decisions); ChatGPT coordinates strategy, research and review; the project owner decides, including whether PR #3 is merged.
- Do not penalise the absence of real products, photography, search, filters, account, 404, policy pages or Shopify features; do penalise any text or behaviour that suggests the store, a product or a policy is real or finished.

## Known limitations and points that need your technical judgement
- **Control borders (M2, from your earlier review):** the sort select, quantity fields and variant buttons border with the text color (`--text`) because `--line` is about 1.5:1. No control-border token exists. Is the stopgap acceptable for a prototype, and is it documented clearly enough?
- **Mobile odd last card:** spans both columns with a fixed 16:9 crop (accepted rule). Check reading order and that it is an intentional wide card, not a stretched image.
- **Gallery:** anchor links into a scroll-snap strip plus a small IntersectionObserver for the position label. Is this sufficiently operable without swipe and clear to assistive technology (`aria-current`, `aria-live`)? The strip has `tabindex="0"`.
- **Mobile menu:** native `<details>`; no focus containment or Escape handling. Acceptable at this stage, or a finding?
- **Sticky add-to-cart bar:** `position:fixed`; check for obscuring focus or content, and the `requestSubmit` call.
- **Cart state toggle** via URL hash, CSS `data-state` (needs JS; without JS only the "with items" state shows).
- Inert placeholder links (`href="#"`) for Search and Remove. Are `aria-label` hints enough?
- Fonts are proposals, loaded from Google Fonts; no licence decision.
- CSS uses only tokens; verify there is no literal color and no new token (see `site.css`).

## Instructions
Please:
1. Review the changes in this branch (the `site-prototype/` folder plus the README and CONTEXTO changes).
2. Check technical and documentary consistency: do README claims match the code and the evidence file? Is anything claimed that was not tested?
3. Evaluate accessibility, responsive design and reduced motion against what is in the files.
4. Identify errors, risks and missing tests.
5. Classify each observation as **Critical / High / Medium / Low**.
6. Separate: **(a) verified findings** (you checked it in the files or by running something), **(b) recommendations**, **(c) items you could not verify**, with the reason.
7. Do **not** propose a general redesign and do **not** modify files.
8. End with one conclusion: **Approved**, **Approved with observations** or **Requires corrections**. This is a technical recommendation; the project owner keeps final approval of any merge.

Report format:
```
Conclusion: <Approved | Approved with observations | Requires corrections>
A. Verified findings   — ID, severity, file/line, evidence, suggested fix
B. Recommendations     — ID, severity, rationale
C. Not verified        — what, why, what would be needed
D. Documentation vs evidence mismatches (if any)
```
