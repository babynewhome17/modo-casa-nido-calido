const {chromium}=require('playwright');
const R='file:///home/claude/modo-casa-nido-calido/site-prototype/';
const pages=['index.html','collection.html','product.html','cart.html'];
function lum(c){const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])}
(async()=>{const b=await chromium.launch();
for(const [w,h] of [[1280,900],[768,900],[390,844]]){
 for(const pg of pages){
  const p=await b.newPage({viewport:{width:w,height:h}});const errs=[];
  p.on('pageerror',e=>errs.push(String(e)));p.on('console',m=>{if(m.type()==='error'&&!/ERR_TUNNEL|Failed to load resource/.test(m.text()))errs.push(m.text())});
  await p.goto(R+pg);await p.waitForTimeout(400);
  const r=await p.evaluate(()=>{
   const o={};o.overflow=document.documentElement.scrollWidth-innerWidth;
   const vis=e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();return s.display!=='none'&&s.visibility!=='hidden'&&r.width>0&&r.height>0};
   const small=[];document.querySelectorAll('a[href],button,select,input:not([type=radio]),summary,.opts label').forEach(e=>{if(!vis(e))return;if(e.closest('.skip'))return;const r=e.getBoundingClientRect();if(r.height<43.5||r.width<43.5){ if(e.tagName==='A'&&e.closest('p,li,dd,.small')&&r.width>=43.5===false&&e.closest('.ftr'))return; small.push((e.tagName+'.'+(e.className||'')+' "'+(e.textContent||e.getAttribute('aria-label')||'').trim().slice(0,24)+'" '+Math.round(r.width)+'x'+Math.round(r.height)))}});
   o.small=small;
   o.grids=[...document.querySelectorAll('.grid,.tiles')].map(g=>({cls:g.className,cols:getComputedStyle(g).gridTemplateColumns.split(' ').length,items:g.children.length,lastSpan:getComputedStyle(g.lastElementChild).gridColumnStart+'/'+getComputedStyle(g.lastElementChild).gridColumnEnd}));
   o.landmarks=['header','nav','main','footer'].map(t=>t+':'+document.querySelectorAll(t).length).join(' ');
   o.h1=document.querySelectorAll('h1').length;
   o.title=document.title;
   // text contrast
   const parse=s=>s.match(/[\d.]+/g).map(Number);
   const bgOf=e=>{while(e){const c=getComputedStyle(e).backgroundColor;const a=parse(c);if(a.length<4||a[3]>0.99)return a.slice(0,3);if(a[3]>0&&a.length===4)return a.slice(0,3);e=e.parentElement}return [255,255,255]};
   const bad=[];const seen=new Set();
   document.querySelectorAll('body *').forEach(e=>{if(!vis(e))return;const t=[...e.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim()).map(n=>n.textContent.trim()).join(' ');if(!t)return;
     const s=getComputedStyle(e);const fg=parse(s.color).slice(0,3);const bg=bgOf(e);const L=c=>{const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};
     const a=L(fg),b=L(bg);const q=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);const px=parseFloat(s.fontSize);const large=px>=24||(px>=18.66&&parseInt(s.fontWeight)>=700);
     if(q<(large?3:4.5)){const k=e.tagName+'.'+e.className+'|'+q.toFixed(2);if(!seen.has(k)){seen.add(k);bad.push(e.tagName+'.'+e.className+' "'+t.slice(0,28)+'" '+q.toFixed(2)+':1 @'+px+'px')}}});
   o.lowContrast=bad;o.textChecked=document.querySelectorAll('body *').length;
   return o});
  console.log(`${pg} @${w}: overflow=${r.overflow} h1=${r.h1} ${r.landmarks} errors=${errs.length?JSON.stringify(errs):'none'} els=${r.textChecked}`);
  if(r.grids.length)console.log('   grids',JSON.stringify(r.grids));
  if(r.small.length)console.log('   targets<44:',r.small.slice(0,8).join(' | '),r.small.length>8?`(+${r.small.length-8})`:'');
  if(r.lowContrast.length)console.log('   contrast issues:',r.lowContrast.slice(0,8).join(' | '));
  await p.screenshot({path:`${__dirname}/${pg.replace('.html','')}_${w}.png`,fullPage:true});await p.close();
 }}
await b.close();})();
