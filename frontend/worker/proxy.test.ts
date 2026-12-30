// @vitest-environment node
import { describe, expect, it, vi } from "vitest";

import { buildUpstreamUrl, CLIENT_ADDRESS_HEADER, ORIGIN_SECRET_HEADER, proxyToApi } from "./proxy";

const API_ORIGIN = "https://rinde-api.example.com";
const SECRET = "x".repeat(40);

describe("buildUpstreamUrl", () => {
  it("traslada ruta y query al origen de la API, sin conservar el host entrante", () => {
    const url = buildUpstreamUrl("https://rinde.example.dev/api/health/ready?x=1", API_ORIGIN);

    expect(url.toString()).toBe("https://rinde-api.example.com/api/health/ready?x=1");
  });
});

describe("proxyToApi", () => {
  it("reenvía el pedido y agrega cabeceras de seguridad", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: "ok" }, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/health/live"),
      API_ORIGIN,
      SECRET,
    );

    const forwarded = fetchMock.mock.calls[0]?.[0] as Request;
    expect(forwarded.url).toBe("https://rinde-api.example.com/api/health/live");
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ok" });
    expect(response.headers.get("Cache-Control")).toBe("no-store");
    expect(response.headers.get("X-Content-Type-Options")).toBe("nosniff");
  });

  it("respeta las cabeceras que ya define la API", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(null, { status: 204, headers: { "Cache-Control": "max-age=60" } }),
        ),
    );

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/x"),
      API_ORIGIN,
      SECRET,
    );

    expect(response.headers.get("Cache-Control")).toBe("max-age=60");
  });

  it("responde 502 con un código estable si falta configurar la API", async () => {
    const response = await proxyToApi(new Request("https://rinde.example.dev/api/x"), "", SECRET);

    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ code: "API_ORIGIN_NOT_CONFIGURED" });
  });

  it("le manda a la API el secreto de origen, y pisa el que mande el visitante", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await proxyToApi(
      new Request("https://rinde.example.dev/api/accounts", {
        headers: { [ORIGIN_SECRET_HEADER]: "inventado" },
      }),
      API_ORIGIN,
      SECRET,
    );

    const forwarded = fetchMock.mock.calls[0]?.[0] as Request;
    expect(forwarded.headers.get(ORIGIN_SECRET_HEADER)).toBe(SECRET);
  });

  it("le manda a la API la dirección del visitante, y pisa la que él invente", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await proxyToApi(
      new Request("https://rinde.example.dev/api/auth/login", {
        headers: { "CF-Connecting-IP": "203.0.113.7", [CLIENT_ADDRESS_HEADER]: "198.51.100.4" },
      }),
      API_ORIGIN,
      SECRET,
    );

    const forwarded = fetchMock.mock.calls[0]?.[0] as Request;
    expect(forwarded.headers.get(CLIENT_ADDRESS_HEADER)).toBe("203.0.113.7");
  });

  it("si Cloudflare no informa la dirección, tampoco pasa la que invente el visitante", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await proxyToApi(
      new Request("https://rinde.example.dev/api/auth/login", {
        headers: { [CLIENT_ADDRESS_HEADER]: "198.51.100.4" },
      }),
      API_ORIGIN,
      SECRET,
    );

    const forwarded = fetchMock.mock.calls[0]?.[0] as Request;
    expect(forwarded.headers.has(CLIENT_ADDRESS_HEADER)).toBe(false);
  });

  it("sin secreto no reenvía nada y dice qué falta configurar", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/x"),
      API_ORIGIN,
      "",
    );

    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ code: "ORIGIN_SECRET_NOT_CONFIGURED" });
  });
  it("informa 503 con un código estable si el borde de Render pide un desafío", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<html>Just a moment...</html>", {
          status: 429,
          headers: { "Content-Type": "text/html", "cf-mitigated": "challenge" },
        }),
      ),
    );

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/auth/me"),
      API_ORIGIN,
      SECRET,
    );

    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ code: "API_UNAVAILABLE" });
    expect(response.headers.get("Retry-After")).toBe("5");
    expect(response.headers.get("Cache-Control")).toBe("no-store");
  });

  it("deja pasar un 429 de la propia API, que es un límite y no un desafío", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ code: "TOO_MANY_ATTEMPTS" }, { status: 429 })),
    );

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/auth/login"),
      API_ORIGIN,
      SECRET,
    );

    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ code: "TOO_MANY_ATTEMPTS" });
  });

  it("informa 502 con un código estable si el origen no responde", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Network connection lost")));

    const response = await proxyToApi(
      new Request("https://rinde.example.dev/api/auth/me"),
      API_ORIGIN,
      SECRET,
    );

    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ code: "API_UNREACHABLE" });
  });
});
