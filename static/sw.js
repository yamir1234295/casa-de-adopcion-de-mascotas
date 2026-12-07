
const VERSION = 'huellitas-v1';
const ESENCIALES = [
  '/offline',
  '/static/estilos.css',
  '/static/smartpass.css',
  '/static/bootstrap/css/bootstrap.min.css',
  '/static/bootstrap/js/bootstrap.bundle.min.js',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png'
];

self.addEventListener('install', (evento) => {
  evento.waitUntil(
    caches.open(VERSION).then((cache) =>
      // Uno por uno: si un archivo falla, los demás igual se guardan.
      Promise.all(ESENCIALES.map((url) => cache.add(url).catch(() => null)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((nombres) => Promise.all(nombres.filter((n) => n !== VERSION).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (evento) => {
  const peticion = evento.request;
  if (peticion.method !== 'GET') return;                     // reservas, solicitudes y validaciones van directo a la red
  const url = new URL(peticion.url);
  if (url.origin !== self.location.origin) return;           // CDN (lector QR), etc.: sin intervenir

  // Navegación entre páginas: red primero; sin red, la página sin conexión.
  if (peticion.mode === 'navigate') {
    evento.respondWith(
      fetch(peticion).catch(() => caches.match('/offline').then((r) => r || Response.error()))
    );
    return;
  }

  // Archivos estáticos: se sirve la copia guardada y se actualiza en segundo plano.
  if (url.pathname.startsWith('/static/') && !url.pathname.startsWith('/static/uploads/')) {
    evento.respondWith(
      caches.open(VERSION).then((cache) =>
        cache.match(peticion, {ignoreSearch: true}).then((guardado) => {
          const red = fetch(peticion).then((respuesta) => {
            if (respuesta && respuesta.ok) cache.put(peticion, respuesta.clone());
            return respuesta;
          }).catch(() => guardado);
          return guardado || red;
        })
      )
    );
  }
});
