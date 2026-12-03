const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();
for(const rm of ['no-preference','reduce']){
 const c=await b.newContext({reducedMotion:rm});const p=await c.newPage();
 await p.goto('file://'+process.argv[2]+'/t.html');await p.waitForTimeout(200);
 const r=await p.evaluate(()=>{const g=id=>{const s=getComputedStyle(document.getElementById(id));return {transitionDuration:s.transitionDuration,animationDuration:s.animationDuration,animationIterationCount:s.animationIterationCount,scrollBehavior:s.scrollBehavior}};return {dur_var:getComputedStyle(document.documentElement).getPropertyValue('--dur').trim(),a_uses_var_dur:g('a'),b_hardcoded_500ms:g('b')}});
 console.log('synthetic page, reducedMotion='+rm,JSON.stringify(r));await c.close();}
await b.close();})();
