const CACHE = "chamados-v33";
const PRECACHE = [
  "/", "/static/index.html", "/static/chamados.html", "/static/prevencao.html",
  "/static/admin.html", "/static/trocar-senha.html",
  "/static/manifest.json", "/static/css/estilo.css",
  "/static/js/app.js", "/static/js/prevencao.js", "/static/js/notificacoes.js",
  "/static/js/anti-duplicidade.js",
  "/static/js/usuarios-abas.js", "/static/js/config-acesso.js",
  "/static/img/LOGO_REDONDO.png", "/static/img/MSCT_JOINHA.png",
  "/static/img/Favicon_Raimundinho.png"
];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE).then((cache) =>
      Promise.all(PRECACHE.map((u) => cache.add(u).catch(() => {})))
    )
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((chaves) =>
        Promise.all(chaves.filter((c) => c !== CACHE).map((c) => caches.delete(c)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  const ehApi = ["/auth", "/chamados", "/cadastro", "/admin", "/unidades", "/prevencao", "/notificacoes"].some(
    (p) => url.pathname.startsWith(p)
  );
  if (ehApi) return;
  event.respondWith(
    caches
      .match(event.request)
      .then((resposta) => resposta || fetch(event.request, { cache: "no-cache" }))
      .catch(() => caches.match("/"))
  );
});