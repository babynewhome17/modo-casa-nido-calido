# 02 — Test evidence (executed checks vs. not executed)

Source commit: `4828cdc` on branch `design-system-v0.2.1`. Base: `main` at `8734b9a`. All outputs below were produced by commands run against that commit in the Claude sandbox (Linux, Chromium via Playwright). Nothing here was copied from memory.

## A. Executed

### A1. Regenerate clean SVGs and verify checksums from the repository root
```
$ python3 -I design-system/v0.2.1/tools/make_svgs.py
dc3911700cc89ec6456252023b3037099dba1b4023e7dc0f8b2dffe126974d2a  star-brown.svg
f03146d0b4ea74c3d915595e8cb54cea5dce5e96226e40f67a84f32324e54d1a  star-ivory.svg
413beaa93883c36c785bd6d09688f834503d7c1497b76dc1ca34dcd80e0da7e4  star-champagne.svg
c0861e9c3264ec2e0d5e552066015bbbe9c7c5370a8cd274aee145625e636749  star-small-brown.svg
$ (cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)
star-brown.svg: OK
star-ivory.svg: OK
star-champagne.svg: OK
star-small-brown.svg: OK
exit=0
$ git status --short design-system/v0.2.1/svg   # empty = regeneration identical to committed files
$ wc -c design-system/v0.2.1/svg/clean-source/*.svg
 362 design-system/v0.2.1/svg/clean-source/star-brown.svg
 362 design-system/v0.2.1/svg/clean-source/star-champagne.svg
 362 design-system/v0.2.1/svg/clean-source/star-ivory.svg
 402 design-system/v0.2.1/svg/clean-source/star-small-brown.svg
1488 total
$ grep -il "c2pa\|<metadata" clean-source/*.svg
(no match: no metadata)
```

### A2. Clean SVGs match star-paths.json (viewBox, path, fill, aria-label, title)
```
star-brown.svg MATCH
star-ivory.svg MATCH
star-champagne.svg MATCH
star-small-brown.svg MATCH
```

### A3. Historical versions
v0.1 against the SHA-256 values recorded when v0.1 was first delivered:
```
tokens.css: OK
design-system.md: OK
wireframes.html: OK
README.md: OK
star-concept.svg: OK
```
v0.1 and v0.2 unchanged since they were first committed (`c5e0109`):
```
$ git diff --stat c5e0109 HEAD -- design-system/v0.1 design-system/v0.2   # empty = no change
(end)
```
Limitation: no SHA-256 values for v0.2 were recorded at delivery time. For v0.2 the evidence is (a) no change since its first commit and (b) a byte-for-byte comparison, done earlier in the sandbox, with the original v0.2 working folder (identical). Ergo cannot reproduce (b) without the sandbox.

### A4. svg/concept originals identical to the v0.2 files
```
identical: star-concept.svg
identical: star-favicon-concept.svg
```

### A5. tools/motion-check.sh run on v0.2.1 (preliminary helper, not proof of compliance)
```
$ sh design-system/v0.2.1/tools/motion-check.sh design-system/v0.2.1
== CSS transitions/animations/keyframes/smooth scroll ==
design-system/v0.2.1/tokens.css:43:  /* Safety net: neutralizes any transition, animation or smooth scroll that forgot to use --dur */
design-system/v0.2.1/tokens.css:44:  *,*::before,*::after{animation-duration:.01ms!important;animation-delay:0s!important;animation-iteration-count:1!important;transition-duration:.01ms!important;transition-delay:0s!important;scroll-behavior:auto!important}
== Transitions NOT using var(--dur) (likely violations) ==
== JavaScript motion and timers ==
== Reminder: also check third-party apps and test with the OS reduced-motion setting ==
```
Reading: the only motion constructs found are the reduced-motion safety net in tokens.css (it matches the grep because the exclusion filter only drops lines containing the text prefers-reduced-motion). No transitions, animations, JS timers or smooth scrolling exist elsewhere, because there is no theme or JavaScript yet. The script cannot see third-party apps, JS-driven motion or real OS behaviour.

### A6. Wireframes rendered in Chromium (Playwright), static file:// load
```
wireframes @1280px {"overflow_px":0,"grids":["g3:3cols/3items","g3:3cols/3items","g3:3cols/9items","g2:2cols/2items","g2:2cols/2items","g3:3cols/6items","g2:2cols/4items","g2:2cols/2items"]}
wireframes @768px {"overflow_px":0,"grids":["g3:3cols/3items","g3:3cols/3items","g3:3cols/9items","g2:2cols/2items","g2:2cols/2items","g3:3cols/6items","g2:2cols/4items","g2:2cols/2items"]}
wireframes @390px {"overflow_px":0,"grids":["g3:3cols/3items","g3:3cols/3items","g3:3cols/9items","g2:2cols/2items","g2:2cols/2items","g3:3cols/6items","g2:2cols/4items","g2:2cols/2items"]}
```
Reading: Home desktop grid = 3 columns for 3 items (the original defect was a 4-column class). No horizontal overflow at 1280, 768 and 390 px. This checks columns and overflow only, not visual quality.

### A7. Reduced motion, synthetic page that loads tokens.css (Chromium, emulated preference)
Test page: element A uses `transition: opacity var(--dur)` plus an infinite animation; element B uses a hard-coded 500ms transition, an infinite animation and `scroll-behavior:smooth`.
```
synthetic page, reducedMotion=no-preference {"dur_var":"150ms","a_uses_var_dur":{"transitionDuration":"0.15s","animationDuration":"2s","animationIterationCount":"infinite","scrollBehavior":"auto"},"b_hardcoded_500ms":{"transitionDuration":"0.5s","animationDuration":"2s","animationIterationCount":"infinite","scrollBehavior":"smooth"}}
synthetic page, reducedMotion=reduce {"dur_var":"0ms","a_uses_var_dur":{"transitionDuration":"1e-05s","animationDuration":"1e-05s","animationIterationCount":"1","scrollBehavior":"auto"},"b_hardcoded_500ms":{"transitionDuration":"1e-05s","animationDuration":"1e-05s","animationIterationCount":"1","scrollBehavior":"auto"}}
```
Reading: with reduce, --dur becomes 0ms and the safety net forces hard-coded transitions/animations to ~0.01ms, 1 iteration and scroll-behavior:auto. This validates the CSS rule in a synthetic page only, not a real theme. (A first attempt of this test used about:blank and did not load tokens.css; its output was discarded and the test repeated with a real file.)

### A8. Reference check in v0.2.1 documentation
A small script checks that every backticked file name in the v0.2.1 `*.md` files exists in the v0.2.1 folder tree.
```
checked 58 refs; unresolved: 0
(An earlier run of this check printed 0 refs because it ran from the wrong directory; it was repeated from the repository root.)
```
Historical `v0.2/AUDIT_RESPONSE.md` and `v0.2/design-system.md` still mention the old sandbox folder names; they were intentionally left unchanged (see CHANGELOG).

## B. Not executed (do not assume they pass)
- Screen reader, keyboard-only walkthrough on a rendered page, any assistive-technology test.
- Real devices or browsers other than Chromium; Safari/iOS and Firefox not tested.
- OS-level reduced-motion on a real page (only the emulated synthetic test A7).
- HTML/CSS validators (W3C) were not run on wireframes.html or tokens.css.
- Contrast ratios were not recomputed for this package. The values in design-system.md were computed earlier in the session; Ergo should recompute the pairs he cares about.
- Fonts (Fraunces/Manrope or any final pair) are not loaded or licensed; only fallback stacks were seen. No font files in the repo.
- Star: no trademark, cultural or favicon testing; legibility at 16 px only checked visually in v0.2.
- Visual review of wireframes by screenshot was not included in this package.
- No Shopify theme, no real content, no products, no suppliers, no checkout exist, so none of that can be tested.
