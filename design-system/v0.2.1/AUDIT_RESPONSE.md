# Response to Ergo's independent review of v0.1

Kept separate on purpose: (1) what Ergo reported, (2) what Claude verified, (3) what Claude changed, (4) what remains open. v0.1 is preserved unchanged in `../v0.1/` (in the original sandbox it was the folder `casa-mode-design-system_v0.1`). Ergo's review was based on pasted code, without rendering; Claude re-checked each point against the real files and in a browser (Chromium, desktop and 390 px wide).

## Summary table
| ID | Ergo's finding | Claude's verification | Decision | Change in v0.2 |
|---|---|---|---|---|
| H1 | `tokens.css` starts without `:root{` | **Not reproduced.** The real file starts with `:root{`. A browser test read `--color-ivory`, `--bg` and `--focus` correctly. The pasted text probably lost its first line when copied (it began with a stray "y"). Original SHA-256 below | Dispute; no change needed | None. Compare hashes to confirm your copy |
| H2 | Focus color `#7A5C22` fails on dark surfaces | **Confirmed.** 2.19:1 on dark brown, 1.99:1 on holiday green (below 3:1) | Accepted | Added `--surface-dark-focus` (champagne). Measured 7.72:1 on dark brown, 5.55:1 on holiday green. Focus on ivory 5.76:1, on sand 4.72:1 |
| M1 | Holiday layer turns `--surface-alt` green without pairing text roles (brown on green 1.10:1) | **Confirmed.** | Accepted; implemented as Ergo recommended | `--surface-alt` stays light in the holiday layer. New paired dark roles (`--surface-dark-bg/-text/-heading/-muted/-accent/-focus`) applied by `.surface-dark` (`.on-dark` kept as alias). Browser-measured contrast on dark surfaces: text 14.50 / 10.42, heading 17.17 / 12.34, muted 10.58 / 7.61, button 14.50 / 10.42 (base / holiday) |
| M2 | Missing states (menu, filter drawer, search no results, empty cart, unavailable variant, errors, 404, policies) | Confirmed | Accepted | Rules in design-system.md section 6d; wireframes for six key states added; 404 and policy pages as rules only |
| M3 | Interactive components lack accessibility criteria | Confirmed | Accepted | Section 6b: focus management, Escape, return of focus, gallery without gestures, native elements, accessible names, form errors, testing plan |
| L1 | SVG contains an unnecessary C2PA manifest | **Confirmed for the delivered file, but not authored by Claude.** The SVG Claude wrote was 409 bytes with no metadata. After delivery through this interface it was 8 KB and contained a C2PA block; the clean files created in v0.2 were also modified when delivered. The interface appears to add it | Accepted as a risk; cannot be fully prevented from here | Plain SVG source and path included in section 10 so the file can be recreated; explicit single-color files added. *[Historical, v0.2 wording; superseded in v0.2.1: regenerate clean SVGs from `svg/star-paths.json` with `tools/make_svgs.py` (design-system.md section 10); `tools/strip_svg_metadata.py` is a last resort only.]* C2PA is not proof of brand rights |
| L2 | Legibility at 16 px unverified; `currentColor` risk | **Confirmed.** Rendered in a browser: at 16 px the first star's long points thin out and the diagonals nearly vanish; reads as a sparkle from about 24–32 px | Accepted | Added `star-favicon-concept.svg` (in v0.2.1: `svg/concept/`) (thicker arms) which reads as an eight-point star more clearly at 16 px but is still tiny and untested for brand use. Explicit-color files `star-brown.svg`, `star-ivory.svg` and `star-champagne.svg` (in v0.2 at the folder root; in v0.2.1 regenerated in `svg/clean-source/`, with the v0.2 versions kept in `../v0.2/`) added; `star-concept.svg` stays `currentColor` for inline use only |
| L3 | Unused breakpoint tokens; 34 px wireframe buttons; no status tokens | Confirmed | Accepted | Breakpoints documented as documentation-only; 34 px marked as low-fidelity only (44 px rule stands); status colors deferred to the forms stage and recorded in 6d |
| L4 | Name replaceability described too narrowly | Confirmed | Accepted | Section 2 now lists titles, metadata, structured data, emails, legal text, social profiles, domain, packaging and support scripts |

## Findings Ergo made that Claude agrees with in spirit
- Keep the system, no rebuild, no Shopify theme yet.
- The 8 items under "Requirements before use as a theme specification" are open except items 1–4, which v0.2 addresses in documentation and tokens. Items 5, 6 and 8 (real fonts and licenses, star tests, real content) remain open.

## Original v0.1 checksums (SHA-256, as created in Claude's environment before this review)
- tokens.css: 121b4b57136589a116fe9154ca7ccce6c5678e9511fccbff774667772baefd5f
- design-system.md: 6ec7aa02ec181af00482a107096e2875dd4ad0352aeab9bbd4f36e68f8272060
- wireframes.html: fab8f68d088e20191f8ba1afd397a91917255f771e7883511a4d6fc572a8ccd6
- README.md: a774efe6ca27c470fa3853ce6cff0d535299109513fb819639189e0e5dbf75db
- star-concept.svg: ca1a535c9e0aa51c860d5cf370dd317c9d641b44d883e6a3c0b4ecdd067f419e (already carried the C2PA block when hashed)

## Still open (not verified by anyone)
Real font files and licenses; screen reader and keyboard testing on a built page; star trademark and cultural review; photography approach; Shopify implementation.
