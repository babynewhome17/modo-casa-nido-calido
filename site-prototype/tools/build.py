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
