/* Inex By Miru — service worker: ใช้งานออฟไลน์ได้ ข้อมูลผู้ใช้อยู่ในเครื่อง ไม่ผ่าน service worker */
const V="inex-v1",CORE=["app.html","manifest.webmanifest","icon-192.png","icon-512.png","apple-touch-icon.png"];
const EXT=/^https:\/\/(fonts\.googleapis\.com|fonts\.gstatic\.com|cdnjs\.cloudflare\.com)\//;
self.addEventListener("install",e=>{e.waitUntil(caches.open(V).then(c=>Promise.all(CORE.map(u=>c.add(u).catch(()=>{})))).then(()=>self.skipWaiting()))});
self.addEventListener("activate",e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener("fetch",e=>{const r=e.request;if(r.method!=="GET")return;const u=new URL(r.url);
if(u.origin===location.origin){
 if(r.mode==="navigate"||/app\.html$/.test(u.pathname)){e.respondWith(fetch(r).then(x=>{if(x.ok){const y=x.clone();caches.open(V).then(c=>c.put("app.html",y))}return x}).catch(()=>caches.match("app.html").then(x=>x||caches.match(r))));return}
 e.respondWith(caches.match(r).then(x=>x||fetch(r).then(y=>{if(y.ok){const z=y.clone();caches.open(V).then(c=>c.put(r,z))}return y})));return}
if(EXT.test(r.url)){e.respondWith(caches.match(r).then(x=>{const n=fetch(r).then(y=>{if(y.ok||y.type==="opaque"){const z=y.clone();caches.open(V).then(c=>c.put(r,z))}return y}).catch(()=>x);return x||n}))}
});
