const CACHE='sunday-shell-v254';
const ASSETS=['/body-scans.js','/bodyspec.js','/rest-complete.wav','/endurance.js','/strava.js','/','/strength-benchmarks.js','/strength-benchmarks-data.js','/style.css','/app.js','/offline.js','/set-tools.js','/workout-order.js','/workout-native.js','/workout-state.js','/workout-finish.js','/appearance.js','/voice.js','/dialogs.js','/templates.js','/program-paths.js','/programs.js','/progression.js','/icon.svg','/icon-192.png','/icon-512.png','/apple-touch-icon.png','/manifest.webmanifest'];
self.addEventListener('install',event=>{event.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)));self.skipWaiting()});
self.addEventListener('activate',event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k)))));self.clients.claim()});
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url);
 if(event.request.method!=='GET'||url.origin!==self.location.origin||!ASSETS.includes(url.pathname))return;
 // Installation fetches a complete new shell; use that version without waiting on the network.
 const asset=event.request.mode==='navigate'&&url.pathname==='/'?'/':event.request;
 event.respondWith(caches.open(CACHE).then(async cache=>(await cache.match(asset))||fetch(event.request)));
});
