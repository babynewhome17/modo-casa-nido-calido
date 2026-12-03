const {chromium}=require('playwright');
const R='/home/claude/modo-casa-nido-calido/design-system/v0.2.1/';
(async()=>{const b=await chromium.launch();
for(const [w,h] of [[1280,900],[768,900],[390,844]]){
 const p=await b.newPage({viewport:{width:w,height:h}});
 await p.goto('file://'+R+'wireframes.html');
 const r=await p.evaluate(()=>({overflow_px:document.documentElement.scrollWidth-innerWidth,grids:[...document.querySelectorAll('.g2,.g3,.g4')].map(e=>e.className+':'+getComputedStyle(e).gridTemplateColumns.split(' ').length+'cols/'+e.children.length+'items')}));
 console.log('wireframes @'+w+'px',JSON.stringify(r));await p.close();}
for(const rm of ['no-preference','reduce']){
 const c=await b.newContext({reducedMotion:rm});const p=await c.newPage();
 await p.setContent('<link rel=stylesheet href="file://'+R+'tokens.css"><style>#a{transition:opacity var(--dur) ease;animation:spin 2s infinite} #b{transition:opacity 500ms;animation:spin 2s infinite;scroll-behavior:smooth} @keyframes spin{to{opacity:.5}}</style><div id=a>a</div><div id=b>b</div>');
 await p.waitForTimeout(200);
 const r=await p.evaluate(()=>{const g=id=>{const s=getComputedStyle(document.getElementById(id));return {transitionDuration:s.transitionDuration,animationDuration:s.animationDuration,animationIterationCount:s.animationIterationCount}};return {dur_var:getComputedStyle(document.documentElement).getPropertyValue('--dur').trim(),a_uses_var:g('a'),b_hardcoded:g('b'),html_scrollBehavior:getComputedStyle(document.documentElement).scrollBehavior}});
 console.log('synthetic page, reducedMotion='+rm,JSON.stringify(r));await c.close();}
await b.close();})();
