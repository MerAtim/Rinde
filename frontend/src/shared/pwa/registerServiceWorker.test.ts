import { describe, expect, it, vi } from "vitest";

import { registerServiceWorker, SERVICE_WORKER_URL } from "./registerServiceWorker";

function fakeWindow(readyState: DocumentReadyState, serviceWorker?: object) {
  const target = new EventTarget();
  return Object.assign(target, {
    document: { readyState },
    navigator: serviceWorker ? { serviceWorker } : {},
  }) as unknown as Window;
}

describe("registerServiceWorker", () => {
  it("espera a que termine la carga para no competirle a la app por la red", () => {
    const register = vi.fn(() => Promise.resolve());
    const target = fakeWindow("loading", { register });

    registerServiceWorker(target);
    expect(register).not.toHaveBeenCalled();

    target.dispatchEvent(new Event("load"));
    expect(register).toHaveBeenCalledExactlyOnceWith(SERVICE_WORKER_URL);
  });

  it("registra enseguida si la página ya cargó, y un fallo no rompe la app", async () => {
    const register = vi.fn(() => Promise.reject(new Error("bloqueado")));

    registerServiceWorker(fakeWindow("complete", { register }));

    expect(register).toHaveBeenCalledOnce();
    await expect(register.mock.results[0]?.value).rejects.toThrow();
  });

  it("sin soporte de service workers no hace nada", () => {
    expect(() => {
      registerServiceWorker(fakeWindow("complete"));
    }).not.toThrow();
  });
});
