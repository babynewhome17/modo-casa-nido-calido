#!/usr/bin/env python3
"""NOT PART OF THE PRODUCTION WORKFLOW. Last resort only.

Production SVGs are generated from svg/star-paths.json with tools/make_svgs.py
(output: svg/clean-source/). Do not use this script to "clean" files normally.

This script edits the given files IN PLACE and removes <metadata> blocks and the
xmlns:c2pa declaration, which destroys provenance information (Content Credentials).
It does not change the artwork. Work on a copy, never on svg/concept/ originals.
Usage: python3 strip_svg_metadata.py copy-of-file.svg [...]
All star assets are conceptual, not approved brand assets."""
import re,sys
for f in sys.argv[1:]:
    s=open(f).read();n=re.sub(r"<metadata>.*?</metadata>","",s,flags=re.S);n=re.sub(r"\s+xmlns:c2pa=\"[^\"]*\"","",n)
    open(f,"w").write(n);print(f,len(s),"->",len(n))
