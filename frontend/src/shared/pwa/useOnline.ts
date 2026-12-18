import { useSyncExternalStore } from "react";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("online", onChange);
  window.addEventListener("offline", onChange);
  return () => {
    window.removeEventListener("online", onChange);
    window.removeEventListener("offline", onChange);
  };
}

/**
 * Si el navegador dice que hay red. Sirve para avisar, no para frenar pedidos.
 *
 * No se usa el onlineManager de TanStack Query: arranca en "con red" y solo
 * cambia con los eventos, así que con la app abierta sin conexión diría que
 * hay red. Tampoco se le cambia ese comportamiento, que es su valor por
 * defecto a propósito: si navigator.onLine se equivoca, un aviso de más es
 * inofensivo; pedidos frenados para siempre no.
 */
export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => navigator.onLine,
    () => true,
  );
}
