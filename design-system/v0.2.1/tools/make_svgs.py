#!/usr/bin/env python3
"""Recreate plain production-source SVGs (no metadata) from svg/star-paths.json. Usage: python3 tools/make_svgs.py
Files and SHA256SUMS are written as UTF-8 bytes with LF line endings on every OS; each hash is computed over exactly the bytes written.
Verify (SHA256SUMS uses filenames relative to svg/clean-source/): cd svg/clean-source && sha256sum -c SHA256SUMS"""
import json,os,hashlib
from xml.sax.saxutils import escape
base=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","svg")
with open(os.path.join(base,"star-paths.json"),encoding="utf-8") as fh: d=json.load(fh)
out=os.path.join(base,"clean-source");os.makedirs(out,exist_ok=True)
q=lambda v:escape(v,{'"':"&quot;"})  # attribute-safe; text is also safe for & < >
sums=[]
for name,(key,fill,label) in d["files"].items():
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{q(d["viewBox"])}" role="img" aria-label="{q(label)}"><title>{escape(label)}</title><path d="{q(d["paths"][key])}" fill="{q(fill)}"/></svg>\n'
    data=svg.encode("utf-8")
    with open(os.path.join(out,name),"wb") as fh: fh.write(data)
    sums.append(hashlib.sha256(data).hexdigest()+"  "+name)
sumdata=("\n".join(sums)+"\n").encode("utf-8")
with open(os.path.join(out,"SHA256SUMS"),"wb") as fh: fh.write(sumdata)
print("\n".join(sums))
