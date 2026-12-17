/**
 * Recarga la página cuando falla la descarga de una pantalla diferida.
 *
 * Cada despliegue cambia el nombre de los archivos (llevan un hash del
 * contenido). Una pestaña abierta desde antes sigue pidiendo los nombres
 * viejos, que ya no existen: la descarga falla y, sin esto, React desarma
 * la app y queda la pantalla vacía. Vite avisa con el evento
 * `vite:preloadError` y recomienda recargar para traer la versión nueva
 * (https://vite.dev/guide/build#load-error-handling).
 *
 * Se recarga una sola vez por ventana de tiempo: si el archivo falta incluso
 * con la versión nueva (o no hay red), recargar de nuevo sería un bucle. En
 * ese caso el error sigue su curso y lo muestra ContentErrorBoundary.
 */
export const RELOAD_MARK_KEY = "rinde:stale-chunk-reload";
export const RELOAD_WINDOW_MS = 10_000;

export function installStaleChunkReload(
  target: Window = window,
  storage: Storage = target.sessionStorage,
  now: () => number = Date.now,
): () => void {
  const onPreloadError = (event: Event) => {
    const last = Number(storage.getItem(RELOAD_MARK_KEY) ?? 0);
    if (now() - last < RELOAD_WINDOW_MS) return;
    storage.setItem(RELOAD_MARK_KEY, String(now()));
    event.preventDefault();
    target.location.reload();
  };
  target.addEventListener("vite:preloadError", onPreloadError);
  return () => {
    target.removeEventListener("vite:preloadError", onPreloadError);
  };
}
