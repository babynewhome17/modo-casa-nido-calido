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
