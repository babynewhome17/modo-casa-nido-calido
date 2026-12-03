import re,os,sys
root=sys.argv[1]; bad=0; n=0
for dp,_,fs in os.walk(root):
    for f in fs:
        if not f.endswith(".md"): continue
        p=os.path.join(dp,f); s=open(p).read()
        for m in re.findall(r'`([A-Za-z0-9_./-]+\.(?:md|svg|css|html|json|py|sh))`',s):
            if "*" in m: continue
            n+=1
            cands=[os.path.join(dp,m),os.path.join(root,m),os.path.join(root,"tools",m),os.path.join(root,"svg",m),os.path.join(root,"svg/concept",m),os.path.join(root,"svg/clean-source",m),os.path.join(dp,"..",m)]
            if not any(os.path.exists(c) for c in cands):
                bad+=1; print("UNRESOLVED",p,m)
print("checked",n,"refs; unresolved:",bad)
