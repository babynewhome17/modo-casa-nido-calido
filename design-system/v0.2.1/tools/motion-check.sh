#!/bin/sh
# Lists every motion-related construct for manual review against the reduced-motion rules (design-system.md section 6e).
# Usage: sh tools/motion-check.sh <folder-with-theme-files>
# LIMITS: preliminary, line-based grep. The filters drop whole lines (a line containing 'prefers-reduced-motion' or '!important'
# can hide other constructs on the same line); minified CSS with several transitions on one line can slip through; JS-driven motion,
# third-party apps and real browser/OS behaviour are not covered. Always exits 0: do NOT use as a CI gate or as proof of compliance.
D="${1:-.}"
echo "== CSS transitions/animations/keyframes/smooth scroll =="
grep -rnE "transition|animation|@keyframes|scroll-behavior" "$D" --include=*.css --include=*.liquid --include=*.html --include=*.scss | grep -v "prefers-reduced-motion"
echo "== Transitions NOT using var(--dur) (likely violations) =="
grep -rnE "transition(-duration)?:" "$D" --include=*.css --include=*.liquid --include=*.html --include=*.scss | grep -v "var(--dur)" | grep -v "!important"
echo "== JavaScript motion and timers =="
grep -rnE "requestAnimationFrame|\.animate\(|setInterval|setTimeout|scrollTo|scrollIntoView|autoplay|<marquee|matchMedia" "$D" --include=*.js --include=*.liquid --include=*.html
echo "== Reminder: also check third-party apps and test with the OS reduced-motion setting =="
