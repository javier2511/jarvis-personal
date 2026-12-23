// Nunca guardar pantallas, datos de sesión ni las respuestas de la API.
// El único recurso sin conexión es un aviso público y estático.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.mode !== 'navigate' || url.origin !== self.location.origin ||
      !['/web/', '/web/index.html'].includes(url.pathname)) return;
  event.respondWith(fetch(event.request).catch(() => new Response(
    '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>Jarvis · Sin conexión</title><body style="background:#040910;color:#e0f8ff;font:1rem system-ui;text-align:center;padding:20vh 8vw">' +
    '<strong style="color:#77edff;letter-spacing:.3em">JARVIS</strong><h1>Sin conexión</h1>' +
    '<p>Conéctate a internet para consultar tus datos y hablar con Jarvis.</p>' +
    '<a style="color:#77edff" href="/web/">Reintentar</a></body></html>',
    {headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}}
  )));
});

self.addEventListener('push', event => {
  event.waitUntil(self.registration.showNotification('Jarvis', {
    body:'Abre tu centro de avisos para ver las novedades.',
    icon:'/web/icon-192.png', tag:'jarvis-avisos'
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({type:'window'});
    const app = windows.find(win => ['/web/','/web/index.html'].includes(new URL(win.url).pathname));
    if (!app) return self.clients.openWindow('/web/#avisos');
    await app.focus();
    app.postMessage('abrir-avisos');
  })());
});
