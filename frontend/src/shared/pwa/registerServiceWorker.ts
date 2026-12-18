/**
 * Registra el service worker (ADR-0039) cuando la página terminó de cargar,
 * para que su instalación no le compita a la app por la red en el arranque.
 *
 * Si falla (navegador sin soporte, modo privado estricto), la app funciona
 * igual: solo no abre sin conexión. Por eso el error no se muestra.
 */
export const SERVICE_WORKER_URL = "/sw.js";

export function registerServiceWorker(target: Window = window): void {
  const { serviceWorker } = target.navigator as Partial<Navigator>;
  if (!serviceWorker) {
    return;
  }
  const register = () => {
    serviceWorker.register(SERVICE_WORKER_URL).catch(() => undefined);
  };
  if (target.document.readyState === "complete") {
    register();
  } else {
    target.addEventListener("load", register, { once: true });
  }
}
