import { describe, expect, it, vi } from "vitest";

import { installStaleChunkReload, RELOAD_MARK_KEY, RELOAD_WINDOW_MS } from "./staleChunks";

function setup(start = 1_000_000) {
  let clock = start;
  const reload = vi.fn();
  const target = new EventTarget() as unknown as Window;
  Object.defineProperty(target, "location", { value: { reload } });
  const storage = window.sessionStorage;
  storage.clear();
  const uninstall = installStaleChunkReload(target, storage, () => clock);
  const fire = () => {
    const event = new Event("vite:preloadError", { cancelable: true });
    target.dispatchEvent(event);
    return event;
  };
  return {
    reload,
    storage,
    uninstall,
    fire,
    advance: (ms: number) => {
      clock += ms;
    },
  };
}

describe("Recarga ante archivos de una versión vieja", () => {
  it("recarga y frena el error cuando falla la descarga de una pantalla", () => {
    const { reload, storage, fire } = setup();

    const event = fire();

    expect(reload).toHaveBeenCalledOnce();
    expect(event.defaultPrevented).toBe(true);
    expect(storage.getItem(RELOAD_MARK_KEY)).not.toBeNull();
  });

  it("si vuelve a fallar enseguida no recarga en bucle: deja pasar el error", () => {
    const { reload, fire, advance } = setup();
    fire();
    advance(RELOAD_WINDOW_MS - 1);

    const event = fire();

    expect(reload).toHaveBeenCalledOnce();
    expect(event.defaultPrevented).toBe(false);
  });

  it("pasado el margen, un despliegue posterior vuelve a recargar", () => {
    const { reload, fire, advance } = setup();
    fire();
    advance(RELOAD_WINDOW_MS);

    fire();

    expect(reload).toHaveBeenCalledTimes(2);
  });

  it("al desinstalarlo deja de escuchar", () => {
    const { reload, fire, uninstall } = setup();
    uninstall();

    fire();

    expect(reload).not.toHaveBeenCalled();
  });
});
