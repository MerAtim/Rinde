import { describe, expect, it } from "vitest";

import { type RoutableRequest, routeFor } from "./routing";

const ORIGIN = "https://rinde.example";
const STATIC = new Set(["/theme-init.js", "/manifest.webmanifest"]);

function request(path: string, overrides: Partial<RoutableRequest> = {}): RoutableRequest {
  return { method: "GET", url: `${ORIGIN}${path}`, mode: "cors", ...overrides };
}

describe("routeFor", () => {
  it("nunca intercepta la API, ni siquiera una descarga que llega como navegación", () => {
    expect(routeFor(request("/api/accounts"), ORIGIN, STATIC)).toBe("network");
    expect(routeFor(request("/api"), ORIGIN, STATIC)).toBe("network");
    expect(routeFor(request("/api/export", { mode: "navigate" }), ORIGIN, STATIC)).toBe("network");
  });

  it("deja pasar lo que no es GET y lo de otro origen", () => {
    expect(routeFor(request("/", { method: "POST", mode: "navigate" }), ORIGIN, STATIC)).toBe(
      "network",
    );
    expect(
      routeFor({ method: "GET", url: "https://otro.example/x.js", mode: "cors" }, ORIGIN, STATIC),
    ).toBe("network");
  });

  it("trata cualquier página como navegación, también las rutas internas", () => {
    expect(routeFor(request("/", { mode: "navigate" }), ORIGIN, STATIC)).toBe("navigation");
    expect(routeFor(request("/accounts?x=1", { mode: "navigate" }), ORIGIN, STATIC)).toBe(
      "navigation",
    );
  });

  it("distingue los archivos con hash de los de nombre fijo", () => {
    expect(routeFor(request("/assets/index-abc123.js"), ORIGIN, STATIC)).toBe("immutable");
    expect(routeFor(request("/theme-init.js"), ORIGIN, STATIC)).toBe("static");
    expect(routeFor(request("/otra-cosa.png"), ORIGIN, STATIC)).toBe("network");
  });

  it("no confunde una ruta que solo empieza parecido a la API", () => {
    expect(routeFor(request("/apis", { mode: "navigate" }), ORIGIN, STATIC)).toBe("navigation");
  });
});
