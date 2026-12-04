const {chromium}=require('playwright');const R='file:///home/claude/modo-casa-nido-calido/site-prototype/';
(async()=>{const b=await chromium.launch();
// JS disabled
const c=await b.newContext({javaScriptEnabled:false,viewport:{width:390,height:844}});const p=await c.newPage();
await p.goto(R+'product.html');
console.log('noJS product: qty +/- visible:',await p.isVisible('.qty button'),'| gallery position label visible:',await p.isVisible('.gal .pos'),'| static aria-current on thumbs:',await p.locator('.gal .nav2 [aria-current]').count());
await p.click('.sticky button[type=submit]');await p.waitForLoadState();console.log('noJS sticky Add to cart navigates to:',p.url().split('/').pop());
await p.goto(R+'product.html');await p.click('form#add button[type=submit]');await p.waitForLoadState();console.log('noJS main Add to cart navigates to:',p.url().split('/').pop());
console.log('noJS cart: state links visible:',await p.isVisible('.statelinks'),'| items visible:',await p.isVisible('.st-items'),'| empty visible:',await p.isVisible('.st-empty'));
await p.goto(R+'index.html');await p.click('.menu summary');console.log('noJS menu opens (native details):',await p.evaluate(()=>document.querySelector('.menu').open));
// JS enabled
const q=await b.newPage({viewport:{width:390,height:844}});await q.goto(R+'product.html');await q.waitForTimeout(500);
console.log('JS product: pos label visible:',await q.isVisible('.gal .pos'),'| text:',await q.textContent('.gal .pos'),'| aria-current on 1:',await q.getAttribute('.gal .nav2 a[data-i="1"]','aria-current'));
await q.click('.qty button[data-d="+"]');console.log('JS qty after +:',await q.inputValue('#q'));
await q.click('.sticky button[type=submit]');await q.waitForLoadState();console.log('JS sticky Add to cart navigates to:',q.url().split('/').pop());
await q.goto(R+'product.html');
console.log('strip role/name:',await q.getAttribute('.gal .strip','role'),'|',await q.getAttribute('.gal .strip','aria-label'));
console.log('selected variant mark:',await q.evaluate(()=>getComputedStyle(document.querySelector('.opts input:checked+span'),'::before').content));
console.log('Search is a link?',await q.locator('a:has-text("Search")').count(),'| not-available controls:',await q.locator('button.na[aria-disabled=true]').count());
await q.goto(R+'cart.html');await q.waitForTimeout(300);
const before=q.url();await q.click('button.na.rm >> nth=0',{force:true});console.log('Remove click changes URL/hash?',q.url()!==before);
await q.click('.btn.block[aria-disabled=true]',{force:true});console.log('Checkout click leaves page?',!q.url().includes('cart.html'),'| aria-disabled:',await q.getAttribute('.btn.block','aria-disabled'));
await b.close()})();
