/**
 * Service worker de Rinde (ADR-0039).
 *
 * Guarda solo el código de la app, nunca datos: la API pasa de largo y lo que
 * devuelve vive en la memoria de la pestaña, como sin service worker. Su único
 * trabajo es que la app instalada abra sin red y explique que no hay conexión,
 * en lugar de la página de error del navegador.
 *
 * El build reemplaza los dos identificadores declarados abajo por la lista de
 * archivos de la cáscara y un hash de esa lista (plugin en vite.config.ts).
 * Cada despliegue con código nuevo cambia el hash, el navegador ve un archivo
 * distinto e instala esta versión, que borra la caché de la anterior.
 */
import { type RoutableRequest, routeFor } from "./routing";

declare const self: ServiceWorkerGlobalScope;
declare const __RINDE_PRECACHE__: readonly string[];
declare const __RINDE_SW_VERSION__: string;

const CACHE_PREFIX = "rinde-shell-";
const CACHE = `${CACHE_PREFIX}${__RINDE_SW_VERSION__}`;
const SHELL = "/";
/**
 * Se busca solo por dirección. Si el servidor responde con Vary (vite preview
 * manda Vary: Origin), la copia guardada en la instalación no coincidiría con
 * el pedido de la página. Los archivos de la cáscara no varían según el pedido.
 */
const MATCH: MultiCacheQueryOptions = { cacheName: CACHE, ignoreVary: true };
const STATIC_PATHS: ReadonlySet<string> = new Set(
  __RINDE_PRECACHE__.filter((path) => path !== SHELL && !path.startsWith("/assets/")),
);

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      // cache: "reload" saltea la caché HTTP: lo guardado sale del servidor.
      await cache.addAll(__RINDE_PRECACHE__.map((path) => new Request(path, { cache: "reload" })));
      // Activar ya: las páginas se piden a la red, así que una pestaña abierta
      // con la versión anterior no se rompe por el cambio.
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE)
          .map((key) => caches.delete(key)),
      );
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const request: RoutableRequest = event.request;
  switch (routeFor(request, self.location.origin, STATIC_PATHS)) {
    case "navigation":
      event.respondWith(networkFirst(event.request, SHELL));
      return;
    case "static":
      event.respondWith(networkFirst(event.request, event.request));
      return;
    case "immutable":
      event.respondWith(cacheFirst(event.request));
      return;
    case "network":
      // Sin respondWith: el navegador lo resuelve como si no hubiera service worker.
      return;
  }
});

/**
 * La red primero; la copia guardada solo si no hay red. Lo que llega de la red
 * no se guarda: la cáscara queda como se instaló, coherente con sus archivos.
 */
async function networkFirst(request: Request, fallback: RequestInfo): Promise<Response> {
  try {
    return await fetch(request);
  } catch (error) {
    const cached = await caches.match(fallback, MATCH);
    if (cached) {
      return cached;
    }
    throw error;
  }
}

/** Un archivo con hash no cambia: si está guardado se usa, y si no se guarda al bajarlo. */
async function cacheFirst(request: Request): Promise<Response> {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(request, MATCH);
  if (cached) {
    return cached;
  }
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
  }
  return response;
}
