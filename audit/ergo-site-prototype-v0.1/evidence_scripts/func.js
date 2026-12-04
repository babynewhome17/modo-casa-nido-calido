const {chromium}=require('playwright');const R='file:///home/claude/modo-casa-nido-calido/site-prototype/';
(async()=>{const b=await chromium.launch();
let p=await b.newPage({viewport:{width:390,height:844}});
await p.goto(R+'index.html');await p.click('.menu summary');
console.log('mobile menu opens:',await p.evaluate(()=>document.querySelector('.menu').open),'| panel links:',await p.evaluate(()=>document.querySelectorAll('.menu .panel a').length));
await p.keyboard.press('Tab');
await p.goto(R+'product.html');
await p.click('.qty button[data-d="+"]');await p.click('.qty button[data-d="+"]');await p.click('.qty button[data-d="-"]');
console.log('qty after +,+,- from 1:',await p.inputValue('#q'));
await p.click('.gal .nav2 a[data-i="3"]');await p.waitForTimeout(600);
console.log('gallery after clicking 3:',await p.textContent('.gal .pos'),'| aria-current on 3:',await p.getAttribute('.gal .nav2 a[data-i="3"]','aria-current'));
console.log('sticky bar visible at 390:',await p.isVisible('.sticky'));
let q=await b.newPage({viewport:{width:1280,height:900}});await q.goto(R+'product.html');console.log('sticky bar visible at 1280:',await q.isVisible('.sticky'));
// unavailable variant
console.log('disabled variant:',await q.evaluate(()=>{const i=document.querySelector('.opts input:disabled');return i?i.nextElementSibling.textContent:'none'}));
// cart state
await q.goto(R+'cart.html#empty');await q.waitForTimeout(200);
console.log('cart #empty: items hidden',!(await q.isVisible('.st-items')),'empty visible',await q.isVisible('.st-empty'));
await q.goto(R+'cart.html');await q.waitForTimeout(200);console.log('cart default: items visible',await q.isVisible('.st-items'),'empty hidden',!(await q.isVisible('.st-empty')));
// focus ring
await q.goto(R+'index.html');await q.keyboard.press('Tab');await q.keyboard.press('Tab');
console.log('first Tab focuses:',await q.evaluate(()=>document.activeElement.className||document.activeElement.tagName),'| skip link visible when focused:',await q.evaluate(()=>{const s=document.querySelector('.skip');return s.getBoundingClientRect().top>=0}));
for(let i=0;i<4;i++)await q.keyboard.press('Tab');
console.log('focus outline:',await q.evaluate(()=>{const s=getComputedStyle(document.activeElement);return s.outlineStyle+' '+s.outlineWidth+' '+s.outlineColor+' on '+document.activeElement.tagName}));
// reduced motion
for(const rm of ['no-preference','reduce']){const c=await b.newContext({reducedMotion:rm,viewport:{width:1280,height:900}});const pg=await c.newPage();await pg.goto(R+'index.html');await pg.waitForTimeout(300);
 console.log('reducedMotion='+rm+': --dur',await pg.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--dur').trim()),'| .btn transition',await pg.evaluate(()=>getComputedStyle(document.querySelector('.btn')).transitionDuration));await c.close();}
// JS disabled
const c2=await b.newContext({javaScriptEnabled:false,viewport:{width:1280,height:900}});const n=await c2.newPage();await n.goto(R+'cart.html');
console.log('no-JS cart: items visible',await n.isVisible('.st-items'),'| empty visible',await n.isVisible('.st-empty'),'(both visible means the toggle needs JS)');
await n.goto(R+'product.html');console.log('no-JS product: add button visible',await n.isVisible('form .btn'));
await b.close()})();
