// Служебный скрипт. Сначала всегда запрашивается свежая версия с сервера, кэш нужен только когда сети нет.
// Поэтому после обновления сервера сайт сразу показывает новый дизайн, а не застрявший старый.
const V = "hin-__VERSION__";
const SHELL = ["/", "/static/style.css", "/static/common.js", "/static/app.js", "/static/extras.js", "/static/theme.js", "/static/calls.js", "/static/feed.js", "/static/chats.js", "/static/premium.js", "/static/pets.js", "/static/search.js", "/static/art/hero.svg", "/static/icon-192.png"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(V).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== V).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.startsWith("/api/") || u.pathname.startsWith("/media/") || u.pathname === "/admin") return;
  if (u.pathname.startsWith("/static/") || e.request.mode === "navigate") {
    e.respondWith(fetch(e.request, { cache: "no-store" }).then((r) => {
      if (r.ok) { const copy = r.clone(); caches.open(V).then((c) => c.put(e.request, copy)); }
      return r;
    }).catch(() => caches.match(e.request).then((hit) => hit || caches.match("/"))));
  }
});
