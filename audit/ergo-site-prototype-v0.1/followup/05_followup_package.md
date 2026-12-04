# Follow-up package: fixes after Ergo's first-pass review (page prototype)

Range `1ba0acd` to `6516a3d` on branch `site-prototype-v0.1` (PR #3, open, NOT merged). Status: implementation response sent; independent verification of the fixes pending. Not an approval by Ergo or the project owner.

Please check (not yet verified by you): P-M1 (sticky button `type=submit form=add`, no `onclick`/`onsubmit`, JS-only controls hidden without JS, README claim narrowed), P-M2 (menu documented as non-modal disclosure), P-B1 (check mark on selected variant), P-B2 (Search/Remove/Checkout `aria-disabled` buttons that do nothing), P-B3 (`role=region` on the gallery strip). Implementation-reported tests (Chromium, Linux): JS off, both Add to cart buttons reach `cart.html`; JS-only controls hidden; JS on, position label and `aria-current` update; no overflow at 320/360/390/768/1280; targets and contrast heuristic with no findings. A regression I introduced and fixed: after Search became a button, the 320 px rule no longer matched and the header overflowed by 31 px.

Scripts: `evidence_scripts/check.js` and `func.js` in the earlier package; the JS-off/on test used here is `func2.js` (included below as text is not necessary: its assertions are listed above). Diff: `04_diff_1ba0acd_to_6516a3d.diff`.

## FILE: `site-prototype/tools/build.py` (12372 bytes, sha256 0a8fe8f7d3e9fc54f1635ec14d79a26f5d3faeb127d134a33b64033d113c0f90)

~~~~~~
#!/usr/bin/env python3
"""Generates the four prototype pages (index, collection, product, cart) so header, footer and
prototype bar stay identical. Placeholder content only: no products, prices, reviews, suppliers or policies.
Usage: python3 site-prototype/tools/build.py   (writes the .html files next to site.css)"""
import json,os
HERE=os.path.dirname(os.path.abspath(__file__));ROOT=os.path.join(HERE,"..")
d=json.load(open(os.path.join(ROOT,"..","design-system","v0.2.1","svg","star-paths.json"),encoding="utf-8"))
STAR=lambda cls="":f'<svg class="{cls}" viewBox="{d["viewBox"]}" aria-hidden="true" focusable="false"><path d="{d["paths"]["small"]}" fill="currentColor"/></svg>'
TOK="../design-system/v0.2.1/tokens.css"
PAGES=[("index.html","Home"),("collection.html","Collection"),("product.html","Product"),("cart.html","Cart")]
def slot(text,ar=None,id=None):
    st=f' style="--ar:{ar}"' if ar else ""
    i=f' id="{id}"' if id else ""
    return f'<div class="slot"{i} role="img" aria-label="Placeholder image: {text}"{st}><span>{text}</span></div>'
def page(fn,title,body,main_cls="",body_cls=""):
    bar="".join(f'<a href="{f}"'+(' aria-current="page"' if f==fn else "")+f'>{n}</a>' for f,n in PAGES)
    cats="".join(f'<a href="collection.html">[Category {i}]</a>' for i in (1,2,3))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · CASA MODE (prototype)</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@300;400&family=Manrope:wght@400;600;700&display=swap">
<link rel="stylesheet" href="{TOK}"><link rel="stylesheet" href="site.css">
</head><body class="{body_cls}">
<a class="skip" href="#main">Skip to content</a>
<div class="proto"><div class="wrap"><b>Prototype</b><span>Layout and styling with placeholder content. Not a store; nothing here is a real product, price or policy.</span><nav aria-label="Prototype pages">{bar}</nav></div></div>
<header class="hdr"><div class="wrap">
 <details class="menu"><summary aria-label="Menu">Menu</summary><div class="panel">{cats}<button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html">Cart</a></div></details>
 <a class="logo" href="index.html" aria-label="CASA MODE, home">{STAR()}<span>CASA MODE</span></a>
 <nav class="nav" aria-label="Main">{cats}</nav>
 <div class="tools"><button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html" aria-label="Cart, 2 items (placeholder)">Cart<span class="count" aria-hidden="true">2</span></a></div>
</div></header>
<main id="main" class="{main_cls}">
{body}
</main>
<footer class="ftr"><div class="wrap">
 <div class="cols">
  <div><h2>CASA MODE</h2><p class="small" style="color:var(--surface-dark-muted)">[One-line store description, written once the brand and products are confirmed.]</p></div>
  <div><h2>Help</h2><ul><li>[Shipping policy: to be written and confirmed]</li><li>[Returns policy: to be written and confirmed]</li><li>[Contact: real contact route to be defined]</li></ul></div>
  <div><h2>Legal</h2><ul><li>[Privacy policy: to be written]</li><li>[Terms: to be written]</li></ul></div>
 </div>
 <p class="fine">Footer links appear only for policies that are real and confirmed. Payment icons appear only for methods actually enabled. CitlaLiving is a provisional name without legal clearance.</p>
</div></footer>
<script src="site.js"></script>
</body></html>
'''
def card(i,wide=False):
    return f'<li><a class="card" href="product.html">{slot("Product photo, 4:5 portrait")}<span class="t">[Product name {i}]</span><span class="p">[Price]</span></a></li>'
# HOME
home=f'''<div class="wrap">
 <section class="hero" aria-labelledby="h1">
  {slot("Hero photograph: a real room in natural light")}
  <div class="copy"><p class="eyebrow">[Collection or season label]</p><h1 id="h1">Fewer things, chosen well.</h1>
   <p class="lead">[One supporting sentence, written from verified facts about the selected products.]</p>
   <a class="btn" href="collection.html">Shop the selection</a></div>
 </section>
</div>
<hr class="hr">
<section class="s" aria-labelledby="c-h"><div class="wrap"><h2 id="c-h">Collections</h2>
 <ul class="tiles">{"".join(f'<li><a class="card" href="collection.html">{slot("Collection photo","3/2")}<span class="t">[Collection name {i}]</span></a></li>' for i in (1,2,3))}</ul>
 <p class="small muted" style="margin-top:var(--s-4)">Only collections that contain real products appear in the real store. Three tiles are shown here as an example of the layout.</p>
</div></section>
<hr class="hr">
<section class="s" aria-labelledby="f-h"><div class="wrap"><h2 id="f-h">Selected products</h2>
 <ul class="grid m2">{"".join(card(i) for i in (1,2,3))}</ul>
 <p class="small muted" style="margin-top:var(--s-4)">Desktop: 3 products = 3 columns (4 = 2×2, 5 = 3 + 2). Mobile: two columns; an odd last card spans both as a wide card. Hidden entirely when fewer than 3 real products exist.</p>
</div></section>
<hr class="hr">
<section class="s" aria-labelledby="b-h"><div class="wrap">
 <div class="divider" role="presentation">{STAR()}</div>
 <h2 id="b-h" style="text-align:center">[Brand philosophy headline]</h2>
 <p class="muted" style="text-align:center;max-width:36rem;margin:0 auto var(--s-6)">[Short statement of how products are chosen. Only claims that can be shown as facts.]</p>
 <div class="evid">
  <div><h3>Materials</h3><p class="small muted">[Verified material facts go here.]</p></div>
  <div><h3>Construction</h3><p class="small muted">[Verified construction facts go here.]</p></div>
  <div><h3>Function</h3><p class="small muted">[Verified use and dimension facts go here.]</p></div>
 </div>
</div></section>'''
# COLLECTION
coll=f'''<div class="wrap">
 <nav class="crumb" aria-label="Breadcrumb"><ol><li><a href="index.html">Home</a></li><li aria-current="page">[Collection name]</li></ol></nav>
 <h1>[Collection name]</h1>
 <p class="muted" style="max-width:36rem">[Short collection description from verified facts.]</p>
 <div class="bar">
  <p class="small muted" style="margin:0" role="status">[7] products</p>
  <div class="field"><label for="sort">Sort</label><select id="sort"><option>Featured</option><option>Price, low to high</option><option>Price, high to low</option></select></div>
 </div>
 <ul class="grid m2">{"".join(card(i) for i in range(1,8))}</ul>
 <p class="small muted" style="margin-top:var(--s-5)">Seven example cards: 3 columns from tablet up (3 + 3 + 1, last row left-aligned, never stretched); on mobile the odd last card spans both columns as an intentional wide card with a fixed 16:9 crop. Filters, pagination and badges are not shown: filters appear only for about 12+ products and cards never carry invented badges, ratings or urgency.</p>
</div>'''
# PRODUCT
shots=["Lifestyle in a room","Clean shot on warm neutral","Detail of material or finish","Scale with a familiar object","In use"]
prod=f'''<div class="wrap">
 <nav class="crumb" aria-label="Breadcrumb"><ol><li><a href="index.html">Home</a></li><li><a href="collection.html">[Collection name]</a></li><li aria-current="page">[Product name]</li></ol></nav>
 <div class="pdp">
  <div class="gal" aria-label="Product images">
   <div class="strip" role="region" tabindex="0" aria-label="Image gallery, scroll sideways or use the numbered buttons below">{"".join(slot("Photo "+str(i)+" of 5: "+t,"4/5",id=f"g{i}") for i,t in enumerate(shots,1))}</div>
   <div class="nav2"><a href="#g1" data-i="1" aria-label="Image 1">1</a><a href="#g2" data-i="2" aria-label="Image 2">2</a><a href="#g3" data-i="3" aria-label="Image 3">3</a><a href="#g4" data-i="4" aria-label="Image 4">4</a><a href="#g5" data-i="5" aria-label="Image 5">5</a><span class="pos" aria-live="polite">Image 1 of 5</span></div>
  </div>
  <div class="info">
   <p class="eyebrow">[Collection name]</p>
   <h1>[Product name]</h1>
   <p class="price">[Price]</p>
   <form id="add" action="cart.html">
    <fieldset><legend>Variant (only if the product has real variants)</legend>
     <div class="opts"><label><input type="radio" name="v" checked><span>[Variant A]</span></label><label><input type="radio" name="v"><span>[Variant B]</span></label><label><input type="radio" name="v" disabled><span>[Variant C] · Unavailable</span></label></div>
    </fieldset>
    <div class="field" style="margin-bottom:var(--s-4)"><label for="q">Quantity</label><div class="qty"><button type="button" data-d="-" aria-label="Decrease quantity">–</button><input id="q" type="number" min="1" max="99" value="1" inputmode="numeric"><button type="button" data-d="+" aria-label="Increase quantity">+</button></div></div>
    <button class="btn block" type="submit">Add to cart</button>
   </form>
   <div class="opt" style="margin:var(--s-5) 0"><b>Shipping and returns summary</b>[Shown only when the policy and delivery information are confirmed. No delivery promise without supplier confirmation.]</div>
   <details class="acc" open><summary>Details</summary><div class="body">[Verified product details.]</div></details>
   <details class="acc"><summary>Materials and care</summary><div class="body">[Verified materials and care.]</div></details>
   <details class="acc"><summary>Dimensions</summary><div class="body">[Verified dimensions, with a diagram.]</div></details>
   <div class="opt" style="margin-top:var(--s-5)"><b>Why we selected it</b>[Appears only when verified evidence exists.]</div>
  </div>
 </div>
 <div class="opt" style="margin-bottom:var(--s-4)"><b>Reviews</b>[Hidden until real, verified reviews exist.]</div>
 <div class="opt"><b>Related products</b>[Hidden when fewer than 3 real items exist.]</div>
</div>
<div class="sticky" role="region" aria-label="Quick add to cart"><span class="pr">[Price]</span><button class="btn" type="submit" form="add">Add to cart</button></div>'''
# CART
def line(i):
    return f'''<li class="line">{slot("Product photo","4/5")}<div class="meta"><a href="product.html" class="t" style="font-weight:600">[Product name {i}]</a><p class="small muted" style="margin:0">[Variant]</p></div>
 <div class="row"><div class="qty"><button type="button" data-d="-" aria-label="Decrease quantity of product {i}">–</button><input type="number" min="1" max="99" value="1" aria-label="Quantity of product {i}"><button type="button" data-d="+" aria-label="Increase quantity of product {i}">+</button></div><span>[Price]</span><button type="button" class="na rm" aria-disabled="true">Remove<span class="sr"> product {i} (not built in this prototype)</span></button></div></li>'''
cart=f'''<div class="wrap" data-state="items">
 <nav class="crumb" aria-label="Breadcrumb"><ol><li><a href="index.html">Home</a></li><li aria-current="page">Cart</li></ol></nav>
 <h1>Cart</h1>
 <p class="small muted statelinks">Prototype state: <a href="#items" data-statelink="items">With items</a> · <a href="#empty" data-statelink="empty">Empty cart</a></p>
 <div class="cart st-items">
  <ul class="lines" aria-label="Cart items">{line(1)}{line(2)}</ul>
  <aside class="sum" aria-label="Order summary"><h2 style="font-size:var(--fs-h3)">Summary</h2>
   <dl><div class="r"><dt>Subtotal</dt><dd style="margin:0">[Amount]</dd></div><div class="r"><dt>Shipping and taxes</dt><dd style="margin:0">Calculated at checkout</dd></div><div class="r tot"><dt>Total</dt><dd style="margin:0">[Shown once calculated]</dd></div></dl>
   <button class="btn block" type="button" aria-disabled="true" aria-describedby="co">Checkout</button>
   <p id="co" class="small muted" style="margin:var(--s-3) 0 0">Checkout is hosted by Shopify and only branded by us. It is not connected in this prototype, so this button does nothing.</p>
  </aside>
 </div>
 <div class="empty st-empty"><h2>Your cart is empty</h2><p class="muted">Browse the collections to find something to add.</p><a class="btn" href="collection.html">View collections</a></div>
</div>'''
for fn,t,b,m,bc in [("index.html","Home",home,"",""),("collection.html","Collection",coll,"",""),("product.html","Product",prod,"","has-sticky"),("cart.html","Cart",cart,"","")]:
    open(os.path.join(ROOT,fn),"w",encoding="utf-8",newline="\n").write(page(fn,t,b,m,bc))
print("built",[p[0] for p in PAGES])
~~~~~~

## FILE: `site-prototype/site.js` (1605 bytes, sha256 4ecbb15438282c146251e8854655d64fa2e701c40c0ac4c49d04b7b9e0ed374f)

~~~~~~
/* Minimal progressive enhancement. The pages are readable without it. */
(function(){
  var d=document;
  d.documentElement.classList.add('js'); // enables the JS-only controls styled in site.css
  // Quantity steppers
  d.querySelectorAll('.qty').forEach(function(q){
    var i=q.querySelector('input');
    q.querySelectorAll('button').forEach(function(b){b.addEventListener('click',function(){
      var v=parseInt(i.value,10)||1;v+=b.dataset.d==='+'?1:-1;i.value=Math.max(1,Math.min(99,v));
    })});
  });
  // Gallery: announce position and mark the current thumbnail
  var strip=d.querySelector('.gal .strip');
  if(strip&&'IntersectionObserver' in window){
    var pos=d.querySelector('.gal .pos'),links=d.querySelectorAll('.gal .nav2 [data-i]'),n=strip.children.length;
    var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){
      var i=[].indexOf.call(strip.children,e.target)+1;
      if(pos)pos.textContent='Image '+i+' of '+n;
      links.forEach(function(a){a.setAttribute('aria-current',String(a.dataset.i==i))});
    }})},{root:strip,threshold:.6});
    [].forEach.call(strip.children,function(c){io.observe(c)});
  }
  // Cart state toggle (prototype only): #empty shows the empty-cart state
  var c=d.querySelector('[data-state]');
  if(c){var set=function(){c.setAttribute('data-state',location.hash==='#empty'?'empty':'items');
    d.querySelectorAll('[data-statelink]').forEach(function(a){a.setAttribute('aria-current',String(a.dataset.statelink===c.getAttribute('data-state')))})};
    window.addEventListener('hashchange',set);set();}
})();
~~~~~~

## FILE: `site-prototype/site.css` (15416 bytes, sha256 7b13f853e6e5833a8db0a35dcf40ee2ad03208ac63f9712622de7d38da4a85b7)

~~~~~~
/* CASA MODE — CitlaLiving (provisional): page prototype styles.
   Uses ONLY tokens from design-system/v0.2.1/tokens.css (linked first). No new colors, no new tokens.
   Placeholder content: this is a layout and styling prototype, not a store. */
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:var(--fs-body)/var(--lh-body) var(--font-body)}
img,svg{max-width:100%}
a{color:var(--text);text-underline-offset:.2em}
a:hover{color:var(--accent-text)}
h1,h2,h3{font-family:var(--font-display);font-weight:300;color:var(--text-strong);line-height:var(--lh-heading);margin:0 0 var(--s-3);text-wrap:balance}
h1{font-size:var(--fs-h1);line-height:var(--lh-tight)}h2{font-size:var(--fs-h2)}h3{font-size:var(--fs-h3);font-weight:400}
p{margin:0 0 var(--s-4)}
.wrap{max-width:var(--container);margin:0 auto;padding-left:max(var(--gutter),env(safe-area-inset-left,0px));padding-right:max(var(--gutter),env(safe-area-inset-right,0px))}
.eyebrow{font-size:var(--fs-caption);letter-spacing:var(--ls-eyebrow);text-transform:uppercase;color:var(--accent-text);font-weight:700;margin:0 0 var(--s-2)}
.muted{color:var(--text-muted)}.small{font-size:var(--fs-small)}
.skip{position:absolute;left:var(--s-3);top:-100px;background:var(--btn-bg);color:var(--btn-text);padding:var(--s-3) var(--s-4);border-radius:var(--radius);z-index:30}
.skip:focus{top:var(--s-3)}
/* Prototype bar: not part of the store UI */
.proto{background:var(--surface-alt);font-size:var(--fs-caption);border-bottom:var(--border)}
.proto .wrap{display:flex;flex-wrap:wrap;gap:var(--s-1) var(--s-4);align-items:center;min-height:var(--tap-min)}
.proto b{letter-spacing:var(--ls-eyebrow);text-transform:uppercase}
.proto nav{display:flex;flex-wrap:wrap;gap:0 var(--s-1);margin-left:auto}
.proto nav a{display:inline-flex;align-items:center;justify-content:center;min-height:var(--tap-min);min-width:var(--tap-min);padding:0 var(--s-2)}
.proto nav a[aria-current="page"]{font-weight:700;text-decoration:none}
/* Header */
.hdr{background:var(--surface);border-bottom:var(--border)}
.hdr .wrap{display:flex;align-items:center;gap:var(--s-1);min-height:64px}
.logo{white-space:nowrap;display:inline-flex;align-items:center;gap:var(--s-2);min-height:var(--tap-min);text-decoration:none;font:400 1.05rem var(--font-display);letter-spacing:.08em;color:var(--text-strong)}
.logo svg{width:22px;height:22px;flex:none}
.nav{display:none}
.hdr .tools{margin-left:auto;display:flex;align-items:center;gap:var(--s-1)}
.hdr .tools a,.menu summary{display:inline-flex;align-items:center;justify-content:center;min-height:var(--tap-min);min-width:var(--tap-min);padding:0 var(--s-2);font-size:var(--fs-small);font-weight:600;text-decoration:none;color:var(--text);cursor:pointer;list-style:none}
.menu summary::-webkit-details-marker{display:none}
.menu{position:relative;order:-1}
.menu[open] summary{background:var(--surface-alt);border-radius:var(--radius)}
.menu .panel{position:absolute;left:0;top:100%;z-index:20;min-width:min(86vw,320px);background:var(--surface);border:var(--border);box-shadow:var(--shadow-raised);padding:var(--s-2);display:flex;flex-direction:column}
.menu .panel a{display:flex;align-items:center;min-height:var(--tap-min);padding:0 var(--s-3);text-decoration:none}
.menu .panel a+a{border-top:var(--border)}
.count{display:inline-grid;place-items:center;min-width:1.4em;height:1.4em;margin-left:var(--s-1);background:var(--btn-bg);color:var(--btn-text);border-radius:99px;font-size:var(--fs-caption)}
/* Buttons and controls (borders use --text; a dedicated control-border token is still open, see README) */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:var(--s-2);min-height:var(--tap-min);padding:0 var(--s-5);background:var(--btn-bg);color:var(--btn-text);border:1px solid var(--btn-bg);border-radius:var(--radius);font:600 var(--fs-small) var(--font-body);text-decoration:none;cursor:pointer;transition:background var(--dur) var(--ease),color var(--dur) var(--ease)}
.btn:hover{color:var(--btn-text);background:var(--text-strong)}
.btn.ghost{background:transparent;color:var(--text);border-color:var(--text)}
.btn.ghost:hover{background:var(--surface-alt);color:var(--text)}
.btn.block{display:flex;width:100%}
.btn[aria-disabled="true"]{background:var(--surface-alt);color:var(--text);border-color:var(--text);cursor:not-allowed}
.field{display:flex;flex-direction:column;gap:var(--s-1);font-size:var(--fs-small);font-weight:600}
select,input[type=number]{min-height:var(--tap-min);padding:0 var(--s-3);border:1px solid var(--text);border-radius:var(--radius);background:var(--surface);color:var(--text);font:inherit}
.qty{display:inline-flex;align-items:stretch;border:1px solid var(--text);border-radius:var(--radius);background:var(--surface)}
.qty button{min-width:var(--tap-min);min-height:var(--tap-min);border:0;background:transparent;color:var(--text);font:600 1.2rem var(--font-body);cursor:pointer}
.qty input{width:3.2rem;border:0;text-align:center;min-height:var(--tap-min);background:transparent;color:var(--text);font:inherit;-moz-appearance:textfield;appearance:textfield}
.qty input::-webkit-outer-spin-button,.qty input::-webkit-inner-spin-button{-webkit-appearance:none;margin:0}
/* Image slots */
.slot{position:relative;aspect-ratio:var(--ar,4/5);background:var(--surface-alt);border-radius:var(--radius);display:flex;align-items:flex-end;padding:var(--s-3);color:var(--text);font-size:var(--fs-caption);overflow:hidden;min-width:0}
.slot span{background:var(--surface);padding:var(--s-1) var(--s-2);border-radius:var(--radius-1)}
/* Optional blocks shown dashed only in the prototype; the real store hides them when empty */
.opt{border:1px dashed var(--text-muted);border-radius:var(--radius);padding:var(--s-4);font-size:var(--fs-small);color:var(--text);background:transparent}
.opt b{display:block;font-size:var(--fs-caption);letter-spacing:var(--ls-eyebrow);text-transform:uppercase;margin-bottom:var(--s-1)}
section.s{padding:var(--s-7) 0}
.hr{border:0;border-top:var(--border);margin:0}
/* Hero: image first on mobile */
.hero{display:grid;gap:var(--s-5);padding:var(--s-5) 0 var(--s-6);align-items:center}
.hero .copy{max-width:34rem}
.hero .lead{font-size:1.125rem;color:var(--text-muted)}
/* Grids: 2 columns mobile; 3 from 640 (fewer than 8 products). Odd last card on mobile spans both columns as an intentional wide card. */
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s-5) var(--s-3);list-style:none;margin:0;padding:0;justify-items:stretch}
.grid>li{min-width:0}
.grid.m2>li:last-child:nth-child(odd){grid-column:1/-1}
.grid.m2>li:last-child:nth-child(odd) .slot{--ar:16/9}
.card{display:block;text-decoration:none;color:var(--text)}
.card:hover .t{text-decoration:underline}
.card .slot{margin-bottom:var(--s-3)}
.card .t{font-weight:600;display:block}
.card .p{color:var(--text-muted);font-size:var(--fs-small)}
.tiles{display:grid;gap:var(--s-3);grid-template-columns:repeat(2,minmax(0,1fr));list-style:none;margin:0;padding:0}
.tiles>li:last-child:nth-child(odd){grid-column:1/-1}
.tiles .slot{--ar:3/2}
.tiles .t{display:block;font-family:var(--font-display);font-size:var(--fs-h3);margin-top:var(--s-2)}
.evid{display:grid;gap:var(--s-5);grid-template-columns:1fr}
.evid h3{font-size:var(--fs-body);font-family:var(--font-body);font-weight:700;margin-bottom:var(--s-1)}
.divider{display:flex;align-items:center;gap:var(--s-4);color:var(--accent);margin:0 auto var(--s-6);max-width:20rem}
.divider::before,.divider::after{content:"";flex:1;border-top:var(--border)}
.divider svg{width:24px;height:24px}
.crumb{padding:var(--s-4) 0;font-size:var(--fs-small);color:var(--text-muted)}
.crumb li{display:flex;align-items:center}
.crumb ol{display:flex;flex-wrap:wrap;gap:var(--s-1) var(--s-2);list-style:none;margin:0;padding:0}
.crumb li+li::before{content:"/";margin-right:var(--s-2)}
.crumb a{color:var(--text-muted);display:inline-flex;align-items:center;justify-content:center;min-height:var(--tap-min);min-width:var(--tap-min)}
.bar{display:flex;flex-wrap:wrap;gap:var(--s-3);align-items:end;justify-content:space-between;padding:var(--s-4) 0;border-top:var(--border);border-bottom:var(--border);margin-bottom:var(--s-5)}
/* Product */
.pdp{display:grid;gap:var(--s-5);padding-bottom:var(--s-7)}
.gal{min-width:0}
.gal .strip{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;gap:var(--s-2);border-radius:var(--radius)}
.gal .strip>.slot{flex:0 0 100%;scroll-snap-align:start}
.gal .nav2{display:flex;flex-wrap:wrap;gap:var(--s-2);align-items:center;margin-top:var(--s-3)}
.gal .nav2 a{display:inline-flex;align-items:center;justify-content:center;min-width:var(--tap-min);min-height:var(--tap-min);border:1px solid var(--text);border-radius:var(--radius);text-decoration:none;font-size:var(--fs-small);font-weight:600;background:var(--surface)}
.gal .nav2 a[aria-current="true"]{background:var(--btn-bg);color:var(--btn-text)}
.gal .pos{display:none;margin-left:auto;font-size:var(--fs-small);color:var(--text-muted)}
.js .gal .pos{display:block}
/* Controls that only work with JavaScript stay hidden without it */
.qty button,.statelinks{display:none}
.js .qty button{display:inline-block}
.js .statelinks{display:block}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
/* Placeholder controls that do nothing: look like text links, state it, never act */
.na{background:none;border:0;padding:0 var(--s-2);min-height:var(--tap-min);min-width:var(--tap-min);font:600 var(--fs-small) var(--font-body);color:var(--text-muted);cursor:not-allowed;text-decoration:line-through;text-decoration-thickness:1px}
.hdr .tools .na{padding:0 var(--s-2)}
.menu .panel .na{display:flex;align-items:center;width:100%;text-align:left;padding:0 var(--s-3);border-top:var(--border);border-radius:0}
.line .na.rm{font-weight:400}
.price{font-size:1.5rem;margin:0 0 var(--s-4)}
fieldset{border:0;margin:0 0 var(--s-4);padding:0;min-width:0}
legend{font-size:var(--fs-small);font-weight:600;padding:0;margin-bottom:var(--s-2)}
.opts{display:flex;flex-wrap:wrap;gap:var(--s-2)}
.opts label{position:relative}
.opts input{position:absolute;opacity:0;inset:0;width:100%;height:100%;margin:0;cursor:pointer}
.opts span{display:inline-flex;align-items:center;min-height:var(--tap-min);padding:0 var(--s-4);border:1px solid var(--text);border-radius:var(--radius);background:var(--surface);font-size:var(--fs-small);font-weight:600}
.opts input:checked+span{background:var(--btn-bg);color:var(--btn-text)}
.opts input:checked+span::before{content:"✓";margin-right:var(--s-2)} /* selection is not shown by color alone */
.opts input:focus-visible+span{outline:2px solid var(--focus);outline-offset:2px}
.opts input:disabled+span{background:var(--surface-alt);text-decoration:line-through;cursor:not-allowed}
details.acc{border-top:var(--border)}
details.acc:last-of-type{border-bottom:var(--border)}
details.acc summary{display:flex;align-items:center;justify-content:space-between;min-height:var(--tap-min);cursor:pointer;font-weight:600;list-style:none}
details.acc summary::-webkit-details-marker{display:none}
details.acc summary::after{content:"+";font-size:1.25rem}
details.acc[open] summary::after{content:"–"}
details.acc .body{padding:0 0 var(--s-4);font-size:var(--fs-small)}
.sticky{position:fixed;left:0;right:0;bottom:0;z-index:15;background:var(--surface);border-top:var(--border);box-shadow:var(--shadow-raised);padding:var(--s-2) max(var(--gutter),env(safe-area-inset-right,0px)) calc(var(--s-2) + env(safe-area-inset-bottom,0px)) max(var(--gutter),env(safe-area-inset-left,0px));display:flex;gap:var(--s-3);align-items:center}
.sticky .pr{font-weight:600}
.sticky .btn{margin-left:auto}
body.has-sticky{padding-bottom:calc(var(--tap-min) + var(--s-6))}
/* Cart */
.cart{display:grid;gap:var(--s-6);padding-bottom:var(--s-7)}
.lines{list-style:none;margin:0;padding:0}
.line{display:grid;grid-template-columns:88px minmax(0,1fr);gap:var(--s-3) var(--s-4);padding:var(--s-4) 0;border-top:var(--border)}
.line .slot{--ar:4/5;padding:var(--s-1)}
.line .slot span{display:none}
.line .meta{min-width:0}
.line .t{display:inline-flex;align-items:center;min-height:var(--tap-min)}
.statelinks a{display:inline-flex;align-items:center;min-height:var(--tap-min);padding:0 var(--s-2)}
.line .row{grid-column:2;display:flex;flex-wrap:wrap;gap:var(--s-3);align-items:center;justify-content:space-between}
.line .rm{display:inline-flex;align-items:center;min-height:var(--tap-min);font-size:var(--fs-small)}
.sum{background:var(--surface);border:var(--border);border-radius:var(--radius);padding:var(--s-5);align-self:start}
.sum dl{margin:0 0 var(--s-4)}
.sum .r{display:flex;justify-content:space-between;gap:var(--s-3);padding:var(--s-2) 0;font-size:var(--fs-small)}
.sum .r.tot{font-weight:700;font-size:var(--fs-body);border-top:var(--border);padding-top:var(--s-3)}
.empty{text-align:center;padding:var(--s-8) 0;max-width:30rem;margin:0 auto}
[data-state="items"] .st-empty,[data-state="empty"] .st-items{display:none}
/* Footer */
.ftr{background:var(--surface-dark-bg);color:var(--surface-dark-text);margin-top:var(--s-8);padding:var(--s-7) 0 var(--s-6);--text:var(--surface-dark-text);--text-muted:var(--surface-dark-muted);--accent:var(--surface-dark-accent);--focus:var(--surface-dark-focus)}
.ftr h2{font:700 var(--fs-caption) var(--font-body);letter-spacing:var(--ls-eyebrow);text-transform:uppercase;color:var(--surface-dark-heading)}
.ftr a{color:var(--surface-dark-text)}
.ftr .cols{display:grid;gap:var(--s-5);grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}
.ftr ul{list-style:none;margin:0;padding:0}
.ftr li{padding:var(--s-1) 0;color:var(--surface-dark-muted);font-size:var(--fs-small)}
.ftr .fine{margin-top:var(--s-6);font-size:var(--fs-caption);color:var(--surface-dark-muted)}
@media (min-width:640px){
  .logo{font-size:1.15rem;letter-spacing:.12em}
  .hdr .wrap{gap:var(--s-3)}
  .hdr .tools a,.menu summary{padding:0 var(--s-3)}
  .hero{grid-template-columns:1fr 1fr;gap:var(--s-6)}
  .hero .slot{order:2;--ar:5/4}
  .grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--s-6) var(--s-5)}
  .grid.m2>li:last-child:nth-child(odd){grid-column:auto}
  .grid.m2>li:last-child:nth-child(odd) .slot{--ar:4/5}
  .tiles{grid-template-columns:repeat(3,minmax(0,1fr))}
  .tiles>li:last-child:nth-child(odd){grid-column:auto}
  .evid{grid-template-columns:repeat(3,1fr)}
  .line{grid-template-columns:120px minmax(0,1fr) auto}
  .line .row{grid-column:auto;flex-direction:column;align-items:flex-end;justify-content:flex-start}
}
@media (min-width:960px){
  .menu{display:none}
  .nav{display:flex;gap:var(--s-1);margin-left:var(--s-6)}
  .nav a{display:inline-flex;align-items:center;min-height:var(--tap-min);padding:0 var(--s-3);text-decoration:none;font-size:var(--fs-small);font-weight:600}
  .hdr .wrap{min-height:72px}
  .hero{padding:var(--s-7) 0 var(--s-8)}
  .pdp{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:var(--s-7);align-items:start}
  .pdp .info{position:sticky;top:var(--s-5)}
  .gal .strip{scroll-snap-type:x mandatory}
  .sticky{display:none}
  body.has-sticky{padding-bottom:0}
  .cart{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:var(--s-7)}
}
@media (max-width:359px){
  .hdr .tools .na{display:none} /* the Search placeholder stays in the menu panel */
}
~~~~~~

## FILE: `site-prototype/README.md` (6418 bytes, sha256 05ed6a0e3708c1ee645332f7a538bc82208e39a935f126cbb40b370a36a9f2fb)

~~~~~~
# CASA MODE — CitlaLiving (provisional): page prototype v0.1

Home, Collection, Product and Cart styled with the real tokens of `design-system/v0.2.1/tokens.css` (linked, not copied, not modified). Static HTML and CSS; a small `site.js` adds optional behaviour. **This is a layout and styling prototype with placeholder content. It is not a store, not a Shopify theme, and nothing in it is a real product, price, review, supplier, policy or delivery promise.**

Built on the visual direction the project owner approved from the preview (Dec 3, 2026): keep the identity and refine. The owner will review the individual pages and details before the design is considered final.

## Files
| File | What it is |
|---|---|
| `index.html`, `collection.html`, `product.html`, `cart.html` | The four pages. Generated by `tools/build.py` so header, footer and prototype bar stay identical; edit the generator, not the HTML |
| `site.css` | Page styles. Uses only tokens from `tokens.css`; defines no colors and no new tokens |
| `site.js` | Quantity buttons, gallery position announcement, cart-state toggle (`cart.html#empty`) |
| `tools/build.py` | Regenerates the four pages from the star paths in `design-system/v0.2.1/svg/star-paths.json` |

Open `index.html` in a browser from the repository (it expects `../design-system/v0.2.1/tokens.css`). Regenerate with `python3 site-prototype/tools/build.py`.

## Rules from design-system.md that these pages follow
- Placeholders are in square brackets. Optional blocks (shipping and returns summary, "why we selected it", reviews, related products) are drawn with a dashed border **only in the prototype**; in a real store they are hidden when there is no verified content.
- Home: image first on mobile, one primary action, collections tiles, selected products (3 = 3 columns; 4 = 2×2 and 5 = 3 + 2 are not drawn), brand block with the star divider, no carousel.
- Grids: 2 columns on mobile, 3 from 640 px (fewer than 8 products). Accepted rule: last incomplete row left-aligned and never stretched (collection example: 7 cards = 3 + 3 + 1); on mobile an odd final card spans two columns as an intentional wide card with a fixed 16:9 crop, in reading order.
- Product: gallery following the five-shot standard with previous/next-free anchor buttons and a position label, variants with a text-marked unavailable state, quantity, add to cart, accordions, sticky add-to-cart bar on mobile and tablet.
- Cart: lines, quantity, remove, summary that shows only amounts that can be computed ("Shipping and taxes: calculated at checkout"), checkout described as Shopify-hosted and not connected, empty-cart state.
- 44 px minimum targets, visible focus ring (`--focus`), skip link, landmarks, one `h1` per page, reduced motion through `--dur` and the token safety net.

## What was checked (Chromium, Linux; nothing else)
- No horizontal overflow at 320, 360, 390, 768 and 1280 px on all four pages.
- Grid columns: Home and Collection 3 columns at 768 and 1280, 2 at 390; the odd last card spans both columns at 390.
- Interactive targets measured at least 44 px in both dimensions at 390, 768 and 1280.
- A scripted check of text against its effective background found no pair below 4.5:1 (3:1 for large text) on the four pages. It is a heuristic over computed colors, not an accessibility audit.
- After the first independent review (Dec 3, 2026), re-run with the fixes: no overflow at 320, 360, 390, 768 and 1280 px; targets and contrast heuristic with no findings; the JavaScript-disabled and JavaScript-enabled behaviours listed above; the selected variant shows a check mark in addition to color; the gallery strip has `role="region"`.
- Behaviour: mobile menu opens, quantity changes, gallery position label follows the selected image, sticky bar shows at 390 and not at 1280, cart empty state toggles, skip link appears on first Tab, focus outline 2 px, `--dur` is 0 ms and the button transition about 0.01 ms with reduced motion emulated.
- With JavaScript disabled (Chromium, JS turned off): both Add to cart buttons submit the form and reach the cart (the sticky one through `form="add"`); the native menu opens; the gallery anchors still scroll to each image. Controls that need JavaScript are hidden there: quantity +/- buttons (the number field stays editable), the gallery position label, the current-image marker and the cart state switch (the cart then shows only the "with items" state).

## Not done, not tested, and open
- **Control borders (M2, blocking before real forms):** the sort select, quantity fields and variant buttons use a `--text` border because the decorative `--line` is only about 1.5:1. No dedicated control-border token has been defined or verified in every state. This is a stopgap, not the final answer.
- Screen readers, a real keyboard-only walkthrough on devices, other browsers (Safari, Firefox) and real devices: not tested. Windows and macOS: not verified (also for the SVG checksum workflow, M1).
- Fonts: Fraunces and Manrope load from Google Fonts here; they are proposals with no licence or self-hosting decision. In a restricted environment the fallback stacks apply.
- Search, account, filters, pagination, 404, policy and contact pages are not built; the menu panel is the only mobile panel.
- **Mobile menu is a non-modal disclosure (`<details>`).** The drawer requirements of design-system.md 6b/6d (full-height panel, focus containment, inert background, focus return, Escape) are **not implemented and not verified**; this menu must not be read as validating them.
- Search, Remove and Checkout are `aria-disabled` buttons that do nothing and say so in their accessible name or nearby text (Search and Remove are drawn struck through to read as unavailable). Nothing simulates a completed action.
- No photography: image slots only. The photography standard (five shots, 4:5) is documented, nothing is shot.
- The brand name CitlaLiving is provisional and not cleared; "CASA MODE" is shown as a replaceable placeholder name. The star is conceptual and untested at favicon size.
- The headline "Fewer things, chosen well." is a provisional line carried over from the v4 prototype, not approved copy.
- Product and supplier validation (15–20 candidates narrowed to 3–5) is still the main business priority; none of these pages reflect validated products.
- Shopify implementation has not started and is out of scope here.
~~~~~~

## FILE: `site-prototype/CHANGELOG.md` (911 bytes, sha256 6bb3221127f27f6b9755d31069c709cedf072f6f08ab4722f09a58872033de43)

~~~~~~
# Changelog — page prototype

## v0.1 (Dec 3, 2026) — candidate, pending the project owner's detailed review
After the first independent review (static; Ergo): sticky add-to-cart is now a real submit button tied to the form with `form="add"` (no `onclick`, no `onsubmit`); JS-only controls hidden without JavaScript and the stale gallery marker removed; README claim about no-JS narrowed; selected variant also shows a check mark; Search, Remove and Checkout are `aria-disabled` buttons that do nothing; gallery strip has `role="region"`; mobile menu documented as a non-modal disclosure whose drawer requirements are not implemented or verified. Header Search placeholder hidden under 360 px (menu keeps it).

First styled version of Home, Collection, Product and Cart on the v0.2.1 tokens, with placeholder content. See `README.md` for what was and was not checked. Design-system files were not modified.
~~~~~~

## FILE: `site-prototype/product.html` (6661 bytes, sha256 1b93127b5392b963610ab71d6eb5fed62a4db5f6603d46460fe1443e1921c32f)

~~~~~~
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Product · CASA MODE (prototype)</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@300;400&family=Manrope:wght@400;600;700&display=swap">
<link rel="stylesheet" href="../design-system/v0.2.1/tokens.css"><link rel="stylesheet" href="site.css">
</head><body class="has-sticky">
<a class="skip" href="#main">Skip to content</a>
<div class="proto"><div class="wrap"><b>Prototype</b><span>Layout and styling with placeholder content. Not a store; nothing here is a real product, price or policy.</span><nav aria-label="Prototype pages"><a href="index.html">Home</a><a href="collection.html">Collection</a><a href="product.html" aria-current="page">Product</a><a href="cart.html">Cart</a></nav></div></div>
<header class="hdr"><div class="wrap">
 <details class="menu"><summary aria-label="Menu">Menu</summary><div class="panel"><a href="collection.html">[Category 1]</a><a href="collection.html">[Category 2]</a><a href="collection.html">[Category 3]</a><button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html">Cart</a></div></details>
 <a class="logo" href="index.html" aria-label="CASA MODE, home"><svg class="" viewBox="0 0 100 100" aria-hidden="true" focusable="false"><path d="M50.0 4.0 L57.3 32.4 L75.5 24.5 L67.6 42.7 L96.0 50.0 L67.6 57.3 L75.5 75.5 L57.3 67.6 L50.0 96.0 L42.7 67.6 L24.5 75.5 L32.4 57.3 L4.0 50.0 L32.4 42.7 L24.5 24.5 L42.7 32.4Z" fill="currentColor"/></svg><span>CASA MODE</span></a>
 <nav class="nav" aria-label="Main"><a href="collection.html">[Category 1]</a><a href="collection.html">[Category 2]</a><a href="collection.html">[Category 3]</a></nav>
 <div class="tools"><button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html" aria-label="Cart, 2 items (placeholder)">Cart<span class="count" aria-hidden="true">2</span></a></div>
</div></header>
<main id="main" class="">
<div class="wrap">
 <nav class="crumb" aria-label="Breadcrumb"><ol><li><a href="index.html">Home</a></li><li><a href="collection.html">[Collection name]</a></li><li aria-current="page">[Product name]</li></ol></nav>
 <div class="pdp">
  <div class="gal" aria-label="Product images">
   <div class="strip" role="region" tabindex="0" aria-label="Image gallery, scroll sideways or use the numbered buttons below"><div class="slot" id="g1" role="img" aria-label="Placeholder image: Photo 1 of 5: Lifestyle in a room" style="--ar:4/5"><span>Photo 1 of 5: Lifestyle in a room</span></div><div class="slot" id="g2" role="img" aria-label="Placeholder image: Photo 2 of 5: Clean shot on warm neutral" style="--ar:4/5"><span>Photo 2 of 5: Clean shot on warm neutral</span></div><div class="slot" id="g3" role="img" aria-label="Placeholder image: Photo 3 of 5: Detail of material or finish" style="--ar:4/5"><span>Photo 3 of 5: Detail of material or finish</span></div><div class="slot" id="g4" role="img" aria-label="Placeholder image: Photo 4 of 5: Scale with a familiar object" style="--ar:4/5"><span>Photo 4 of 5: Scale with a familiar object</span></div><div class="slot" id="g5" role="img" aria-label="Placeholder image: Photo 5 of 5: In use" style="--ar:4/5"><span>Photo 5 of 5: In use</span></div></div>
   <div class="nav2"><a href="#g1" data-i="1" aria-label="Image 1">1</a><a href="#g2" data-i="2" aria-label="Image 2">2</a><a href="#g3" data-i="3" aria-label="Image 3">3</a><a href="#g4" data-i="4" aria-label="Image 4">4</a><a href="#g5" data-i="5" aria-label="Image 5">5</a><span class="pos" aria-live="polite">Image 1 of 5</span></div>
  </div>
  <div class="info">
   <p class="eyebrow">[Collection name]</p>
   <h1>[Product name]</h1>
   <p class="price">[Price]</p>
   <form id="add" action="cart.html">
    <fieldset><legend>Variant (only if the product has real variants)</legend>
     <div class="opts"><label><input type="radio" name="v" checked><span>[Variant A]</span></label><label><input type="radio" name="v"><span>[Variant B]</span></label><label><input type="radio" name="v" disabled><span>[Variant C] · Unavailable</span></label></div>
    </fieldset>
    <div class="field" style="margin-bottom:var(--s-4)"><label for="q">Quantity</label><div class="qty"><button type="button" data-d="-" aria-label="Decrease quantity">–</button><input id="q" type="number" min="1" max="99" value="1" inputmode="numeric"><button type="button" data-d="+" aria-label="Increase quantity">+</button></div></div>
    <button class="btn block" type="submit">Add to cart</button>
   </form>
   <div class="opt" style="margin:var(--s-5) 0"><b>Shipping and returns summary</b>[Shown only when the policy and delivery information are confirmed. No delivery promise without supplier confirmation.]</div>
   <details class="acc" open><summary>Details</summary><div class="body">[Verified product details.]</div></details>
   <details class="acc"><summary>Materials and care</summary><div class="body">[Verified materials and care.]</div></details>
   <details class="acc"><summary>Dimensions</summary><div class="body">[Verified dimensions, with a diagram.]</div></details>
   <div class="opt" style="margin-top:var(--s-5)"><b>Why we selected it</b>[Appears only when verified evidence exists.]</div>
  </div>
 </div>
 <div class="opt" style="margin-bottom:var(--s-4)"><b>Reviews</b>[Hidden until real, verified reviews exist.]</div>
 <div class="opt"><b>Related products</b>[Hidden when fewer than 3 real items exist.]</div>
</div>
<div class="sticky" role="region" aria-label="Quick add to cart"><span class="pr">[Price]</span><button class="btn" type="submit" form="add">Add to cart</button></div>
</main>
<footer class="ftr"><div class="wrap">
 <div class="cols">
  <div><h2>CASA MODE</h2><p class="small" style="color:var(--surface-dark-muted)">[One-line store description, written once the brand and products are confirmed.]</p></div>
  <div><h2>Help</h2><ul><li>[Shipping policy: to be written and confirmed]</li><li>[Returns policy: to be written and confirmed]</li><li>[Contact: real contact route to be defined]</li></ul></div>
  <div><h2>Legal</h2><ul><li>[Privacy policy: to be written]</li><li>[Terms: to be written]</li></ul></div>
 </div>
 <p class="fine">Footer links appear only for policies that are real and confirmed. Payment icons appear only for methods actually enabled. CitlaLiving is a provisional name without legal clearance.</p>
</div></footer>
<script src="site.js"></script>
</body></html>
~~~~~~

## FILE: `site-prototype/cart.html` (5786 bytes, sha256 15903106d9aa570a673abf85c685fd732720732dbf8bc51b0a21c2eef157cf44)

~~~~~~
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cart · CASA MODE (prototype)</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@300;400&family=Manrope:wght@400;600;700&display=swap">
<link rel="stylesheet" href="../design-system/v0.2.1/tokens.css"><link rel="stylesheet" href="site.css">
</head><body class="">
<a class="skip" href="#main">Skip to content</a>
<div class="proto"><div class="wrap"><b>Prototype</b><span>Layout and styling with placeholder content. Not a store; nothing here is a real product, price or policy.</span><nav aria-label="Prototype pages"><a href="index.html">Home</a><a href="collection.html">Collection</a><a href="product.html">Product</a><a href="cart.html" aria-current="page">Cart</a></nav></div></div>
<header class="hdr"><div class="wrap">
 <details class="menu"><summary aria-label="Menu">Menu</summary><div class="panel"><a href="collection.html">[Category 1]</a><a href="collection.html">[Category 2]</a><a href="collection.html">[Category 3]</a><button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html">Cart</a></div></details>
 <a class="logo" href="index.html" aria-label="CASA MODE, home"><svg class="" viewBox="0 0 100 100" aria-hidden="true" focusable="false"><path d="M50.0 4.0 L57.3 32.4 L75.5 24.5 L67.6 42.7 L96.0 50.0 L67.6 57.3 L75.5 75.5 L57.3 67.6 L50.0 96.0 L42.7 67.6 L24.5 75.5 L32.4 57.3 L4.0 50.0 L32.4 42.7 L24.5 24.5 L42.7 32.4Z" fill="currentColor"/></svg><span>CASA MODE</span></a>
 <nav class="nav" aria-label="Main"><a href="collection.html">[Category 1]</a><a href="collection.html">[Category 2]</a><a href="collection.html">[Category 3]</a></nav>
 <div class="tools"><button type="button" class="na" aria-disabled="true">Search<span class="sr"> (not built in this prototype)</span></button><a href="cart.html" aria-label="Cart, 2 items (placeholder)">Cart<span class="count" aria-hidden="true">2</span></a></div>
</div></header>
<main id="main" class="">
<div class="wrap" data-state="items">
 <nav class="crumb" aria-label="Breadcrumb"><ol><li><a href="index.html">Home</a></li><li aria-current="page">Cart</li></ol></nav>
 <h1>Cart</h1>
 <p class="small muted statelinks">Prototype state: <a href="#items" data-statelink="items">With items</a> · <a href="#empty" data-statelink="empty">Empty cart</a></p>
 <div class="cart st-items">
  <ul class="lines" aria-label="Cart items"><li class="line"><div class="slot" role="img" aria-label="Placeholder image: Product photo" style="--ar:4/5"><span>Product photo</span></div><div class="meta"><a href="product.html" class="t" style="font-weight:600">[Product name 1]</a><p class="small muted" style="margin:0">[Variant]</p></div>
 <div class="row"><div class="qty"><button type="button" data-d="-" aria-label="Decrease quantity of product 1">–</button><input type="number" min="1" max="99" value="1" aria-label="Quantity of product 1"><button type="button" data-d="+" aria-label="Increase quantity of product 1">+</button></div><span>[Price]</span><button type="button" class="na rm" aria-disabled="true">Remove<span class="sr"> product 1 (not built in this prototype)</span></button></div></li><li class="line"><div class="slot" role="img" aria-label="Placeholder image: Product photo" style="--ar:4/5"><span>Product photo</span></div><div class="meta"><a href="product.html" class="t" style="font-weight:600">[Product name 2]</a><p class="small muted" style="margin:0">[Variant]</p></div>
 <div class="row"><div class="qty"><button type="button" data-d="-" aria-label="Decrease quantity of product 2">–</button><input type="number" min="1" max="99" value="1" aria-label="Quantity of product 2"><button type="button" data-d="+" aria-label="Increase quantity of product 2">+</button></div><span>[Price]</span><button type="button" class="na rm" aria-disabled="true">Remove<span class="sr"> product 2 (not built in this prototype)</span></button></div></li></ul>
  <aside class="sum" aria-label="Order summary"><h2 style="font-size:var(--fs-h3)">Summary</h2>
   <dl><div class="r"><dt>Subtotal</dt><dd style="margin:0">[Amount]</dd></div><div class="r"><dt>Shipping and taxes</dt><dd style="margin:0">Calculated at checkout</dd></div><div class="r tot"><dt>Total</dt><dd style="margin:0">[Shown once calculated]</dd></div></dl>
   <button class="btn block" type="button" aria-disabled="true" aria-describedby="co">Checkout</button>
   <p id="co" class="small muted" style="margin:var(--s-3) 0 0">Checkout is hosted by Shopify and only branded by us. It is not connected in this prototype, so this button does nothing.</p>
  </aside>
 </div>
 <div class="empty st-empty"><h2>Your cart is empty</h2><p class="muted">Browse the collections to find something to add.</p><a class="btn" href="collection.html">View collections</a></div>
</div>
</main>
<footer class="ftr"><div class="wrap">
 <div class="cols">
  <div><h2>CASA MODE</h2><p class="small" style="color:var(--surface-dark-muted)">[One-line store description, written once the brand and products are confirmed.]</p></div>
  <div><h2>Help</h2><ul><li>[Shipping policy: to be written and confirmed]</li><li>[Returns policy: to be written and confirmed]</li><li>[Contact: real contact route to be defined]</li></ul></div>
  <div><h2>Legal</h2><ul><li>[Privacy policy: to be written]</li><li>[Terms: to be written]</li></ul></div>
 </div>
 <p class="fine">Footer links appear only for policies that are real and confirmed. Payment icons appear only for methods actually enabled. CitlaLiving is a provisional name without legal clearance.</p>
</div></footer>
<script src="site.js"></script>
</body></html>
~~~~~~

## FILE: `audit/ergo-site-prototype-v0.1/REVIEW_1_RESPONSE.md` (2401 bytes, sha256 af587e6cfdf13544cf5079fec2427c0eb96534d2205403265578830ae2eb8fbb)

~~~~~~
# Response to Ergo's first-pass review of the page prototype

Ergo's review was static (no scripts, Chromium or measurements run) and found no critical or high findings. Each finding was re-read against the code before changing it. The files `00`–`03` in this folder are a snapshot of commit `1ba0acd`; the follow-up is in the branch history.

| ID | Sev. | Verified in code | Change |
|---|---|---|---|
| P-M1 | Medium | Yes: sticky button was `type="button"` with `onclick=requestSubmit()`; form had a no-op `onsubmit`; gallery anchors worked but the label and `aria-current` stayed stale without JS; README claim too broad. | Form `id="add"`; sticky button `type="submit" form="add"`; `onclick` and `onsubmit` removed; no static `aria-current`; JS-only controls (quantity +/-, position label, cart state switch) hidden without JS via an `html.js` class; README claim rewritten. Tested with JS off and on: both Add to cart buttons reach `cart.html`. |
| P-M2 | Medium (requirement) | Yes: native `<details>`, no focus containment, inert background, focus return or Escape handling. | Documented as a non-modal disclosure whose drawer requirements are not implemented or verified. No drawer built. |
| P-B1 | Low | Yes: checked variant changed only fill and text color. | A check mark is added before the selected variant label; focus style kept. |
| P-B2 | Low | Yes: Search and Remove used `href="#"`; Checkout was a focusable button with no behaviour. | They are now `aria-disabled` buttons that do nothing (tested: no URL change, no navigation), with "not built" in the accessible name or nearby text. |
| P-B3 | Low | Yes: generic `div` with `tabindex` and `aria-label`. | `role="region"` added; label now refers to the numbered buttons. |

Re-tests (Chromium, Linux): no overflow at 320, 360, 390, 768, 1280 px; targets and contrast heuristic: no findings; behaviours listed in `site-prototype/README.md`. A side effect found and fixed: the 320 px rule that hid the header Search link no longer matched after it became a button, which caused a 31 px overflow; it was corrected and re-measured.

Not done: screen reader, other browsers, real devices, Windows/macOS; the M2 3:1 control-border token remains open and blocking before real forms. Status wording: implementation response sent; independent verification of the fixes pending. This is not an approval by Ergo or by the project owner.
~~~~~~
