/**
 * Marcas de "ya lo vi" que se guardan en el navegador, como ocultar los
 * primeros pasos o haber hecho el recorrido. No son datos de la persona: si el
 * navegador no deja guardar (navegación privada estricta), la app sigue igual
 * y la marca dura lo que dure la pantalla.
 *
 * Las claves van versionadas y por usuario: en una compu compartida, lo que
 * hace una cuenta no cambia lo que ve otra, y si el contenido cambia se sube
 * la versión para volver a mostrarlo.
 */
export function readFlag(key: string | null): boolean {
  if (!key) return false;
  try {
    return localStorage.getItem(key) === "true";
  } catch {
    return false;
  }
}

export function writeFlag(key: string): void {
  try {
    localStorage.setItem(key, "true");
  } catch {
    // Sin almacenamiento no se recuerda: alcanza con el estado de la pantalla.
  }
}
