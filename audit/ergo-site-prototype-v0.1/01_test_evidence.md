# 01 — Test evidence (executed vs not executed)

Source commit `1ba0acd` on branch `site-prototype-v0.1` (PR #3, open, NOT merged). Outputs below were produced now by the scripts in `evidence_scripts/` (Chromium via Playwright, Linux). Scripts open the pages from a local clone via file://.

## A. Executed

### A1. Generator is deterministic
```
$ python3 site-prototype/tools/build.py && git status --short -- site-prototype   # empty = regenerated pages identical to committed
(end)
```

### A2. Layout, targets, contrast heuristic, landmarks (check.js) at 1280, 768, 390 px
```
index.html @1280: overflow=0 h1=1 header:1 nav:2 main:1 footer:1 errors=none els=124
   grids [{"cls":"tiles","cols":3,"items":3,"lastSpan":"auto/auto"},{"cls":"grid m2","cols":3,"items":3,"lastSpan":"auto/auto"}]
collection.html @1280: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=112
   grids [{"cls":"grid m2","cols":3,"items":7,"lastSpan":"auto/auto"}]
product.html @1280: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=124
cart.html @1280: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=108
index.html @768: overflow=0 h1=1 header:1 nav:2 main:1 footer:1 errors=none els=124
   grids [{"cls":"tiles","cols":3,"items":3,"lastSpan":"auto/auto"},{"cls":"grid m2","cols":3,"items":3,"lastSpan":"auto/auto"}]
collection.html @768: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=112
   grids [{"cls":"grid m2","cols":3,"items":7,"lastSpan":"auto/auto"}]
product.html @768: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=124
cart.html @768: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=108
index.html @390: overflow=0 h1=1 header:1 nav:2 main:1 footer:1 errors=none els=124
   grids [{"cls":"tiles","cols":2,"items":3,"lastSpan":"1/-1"},{"cls":"grid m2","cols":2,"items":3,"lastSpan":"1/-1"}]
collection.html @390: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=112
   grids [{"cls":"grid m2","cols":2,"items":7,"lastSpan":"1/-1"}]
product.html @390: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=124
cart.html @390: overflow=0 h1=1 header:1 nav:3 main:1 footer:1 errors=none els=108
```
Reading: a line without a 'targets<44' or 'contrast issues' entry means none were found. The contrast check compares each text element's computed color with the first opaque ancestor background; it is a heuristic, not an audit. Screenshots are not included.

### A3. Overflow at 320 and 360 px
```
320 index overflow_px 0
320 collection overflow_px 0
320 product overflow_px 0
320 cart overflow_px 0
360 index overflow_px 0
360 collection overflow_px 0
360 product overflow_px 0
360 cart overflow_px 0
```

### A4. Behaviour (func.js)
```
mobile menu opens: true | panel links: 5
qty after +,+,- from 1: 2
gallery after clicking 3: Image 3 of 5 | aria-current on 3: true
sticky bar visible at 390: true
sticky bar visible at 1280: false
disabled variant: [Variant C] · Unavailable
cart #empty: items hidden true empty visible true
cart default: items visible true empty hidden true
first Tab focuses: A | skip link visible when focused: false
focus outline: solid 2px rgb(122, 92, 34) on A
reducedMotion=no-preference: --dur 150ms | .btn transition 0.15s, 0.15s
reducedMotion=reduce: --dur 0ms | .btn transition 1e-05s
no-JS cart: items visible true | empty visible false (both visible means the toggle needs JS)
no-JS product: add button visible true
```
Note on the skip link line: the test pressed Tab twice before measuring it, so 'false' there is a test artefact; measured separately, the skip link is at top:-100px before Tab and top:12px after one Tab.

### A5. Design-system files untouched by this branch
```
$ git diff --stat 94b2ec9 HEAD -- design-system   # empty = unchanged
(end)
```

## B. Not executed
- Screen readers, assistive technology, a real keyboard-only walkthrough on devices.
- Browsers other than Chromium (Safari, Firefox), real devices, Windows, macOS.
- HTML/CSS validators (W3C).
- Print styles, zoom to 200%/400% and text-spacing overrides.
- Real fonts: Google Fonts did not load in the sandbox; fallback stacks were rendered.
- Contrast of states not rendered (hover, disabled beyond the one unavailable variant).
- Any Shopify behaviour: none exists.
