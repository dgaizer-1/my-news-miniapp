/* Cache the app shell, not live API or external images. A free Render wake-up
   can take a minute. Cached HTML opens immediately; live refresh is separate. */
"use strict";
const CACHE="svodka-shell-v23";
const ROOT="/";
const ASSETS=[
 "/static/style.css?v=2.3","/static/app.js?v=2.3",
 "/static/manifest.webmanifest?v=2.1.1","/static/icon-192.png?v=2.1.1",
 "/static/icon-512.png?v=2.1.1","/static/icon-180.png?v=2.1.1","/static/icon.svg?v=2.1.1"
];
async function shellResponse(response){
 if(!response.ok||!(response.headers.get("content-type")||"").includes("text/html"))return false;
 // Never cache Render's cold-start/interstitial or a proxy error as our app.
 const html=await response.clone().text();
 return html.includes('id="demoBanner"')&&html.includes('name="app-version" content="2.3"');
}
self.addEventListener("install",event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 await cache.addAll(ASSETS.map(url=>new Request(url,{cache:"reload"})));
 const root=await fetch(ROOT,{cache:"reload"});
 if(!await shellResponse(root))throw Error("App shell unavailable");
 await cache.put(ROOT,root);
 await self.skipWaiting();
})()));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
 const keys=await caches.keys();
 await Promise.all(keys.filter(k=>k!==CACHE&&k.startsWith("svodka-")).map(k=>caches.delete(k)));
 await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
 const req=event.request,u=new URL(req.url);
 if(req.method!=="GET"||u.origin!==self.location.origin)return;
 if(req.mode==="navigate"&&u.pathname==="/"){
  const check=(async()=>{
   try{
    const r=await fetch(req,{cache:"no-cache"});
    if(await shellResponse(r)){const c=await caches.open(CACHE);await c.put(ROOT,r.clone())}
    return r;
   }catch{return null}
  })();
  event.waitUntil(check.then(()=>{}));
  event.respondWith((async()=>{
   const cache=await caches.open(CACHE);
   const saved=await cache.match(ROOT);
   return saved||await check||new Response("Нет соединения. Откройте приложение позже.",{status:503,headers:{"Content-Type":"text/plain; charset=utf-8"}});
  })());
  return;
 }
 // Versioned assets are immutable within a build; don't serve stale API responses.
 if(ASSETS.includes(u.pathname+u.search)){
  event.respondWith((async()=>{
   const cache=await caches.open(CACHE);
   const cached=await cache.match(req);
   if(cached)return cached;
   const r=await fetch(req);if(r.ok)await cache.put(req,r.clone());return r;
  })());
 }
});
