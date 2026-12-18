import { afterEach, describe, expect, it, vi } from "vitest";

import { readFlag, writeFlag } from "./flags";

describe("marcas guardadas en el navegador", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("lee lo que se guardó con la misma clave", () => {
    expect(readFlag("rinde:prueba:v1:lucia")).toBe(false);
    writeFlag("rinde:prueba:v1:lucia");
    expect(readFlag("rinde:prueba:v1:lucia")).toBe(true);
    expect(readFlag("rinde:prueba:v1:otro")).toBe(false);
  });

  it("sin clave, todavía no hay a quién recordarle nada", () => {
    expect(readFlag(null)).toBe(false);
  });

  it("si el navegador no deja guardar, no rompe", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("bloqueado", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("bloqueado", "SecurityError");
    });
    expect(() => {
      writeFlag("rinde:prueba:v1:lucia");
    }).not.toThrow();
    expect(readFlag("rinde:prueba:v1:lucia")).toBe(false);
  });
});
