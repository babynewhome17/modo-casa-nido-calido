#!/usr/bin/env python3
"""Recreate plain production-source SVGs (no metadata) from svg/star-paths.json. Usage: python3 tools/make_svgs.py
Verify (SHA256SUMS uses filenames relative to svg/clean-source/): cd svg/clean-source && sha256sum -c SHA256SUMS"""
import json,os,hashlib
base=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","svg");d=json.load(open(os.path.join(base,"star-paths.json")));out=os.path.join(base,"clean-source");os.makedirs(out,exist_ok=True)
sums=[]
for name,(key,fill,label) in d["files"].items():
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{d["viewBox"]}" role="img" aria-label="{label}"><title>{label}</title><path d="{d["paths"][key]}" fill="{fill}"/></svg>\n'
    open(os.path.join(out,name),"w").write(svg);sums.append(hashlib.sha256(svg.encode()).hexdigest()+"  "+name)
open(os.path.join(out,"SHA256SUMS"),"w").write("\n".join(sums)+"\n");print("\n".join(sums))
