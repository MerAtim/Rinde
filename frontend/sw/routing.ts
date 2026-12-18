/**
 * Qué hace el service worker con cada pedido (ADR-0039).
 *
 * * `network`: no interviene. Es el caso de la API y de todo lo que no sea
 *   código de la app: los datos financieros nunca pasan por una caché.
 * * `navigation`: una página. Va a la red y, solo si no hay red, se responde
 *   con la cáscara guardada (index.html), que muestra el aviso sin conexión.
 * * `immutable`: un archivo de /assets/. Su nombre lleva el hash del
 *   contenido, así que una copia guardada nunca queda vieja.
 * * `static`: otro archivo propio de la cáscara cuyo nombre no cambia
 *   (theme-init.js, el manifest, el ícono). Primero la red, por si cambió.
 */
export type Route = "network" | "navigation" | "immutable" | "static";

export interface RoutableRequest {
  readonly method: string;
  readonly url: string;
  readonly mode: string;
}

export function routeFor(
  request: RoutableRequest,
  origin: string,
  staticPaths: ReadonlySet<string>,
): Route {
  if (request.method !== "GET") {
    return "network";
  }
  const url = new URL(request.url);
  if (url.origin !== origin || url.pathname === "/api" || url.pathname.startsWith("/api/")) {
    // Una descarga de la API (exportar los datos) también llega como navegación:
    // se descarta antes de mirar el modo.
    return "network";
  }
  if (request.mode === "navigate") {
    return "navigation";
  }
  if (url.pathname.startsWith("/assets/")) {
    return "immutable";
  }
  if (staticPaths.has(url.pathname)) {
    return "static";
  }
  return "network";
}
