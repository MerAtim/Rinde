import { expect, test } from "@playwright/test";

import { mockSession } from "./session";

/**
 * La app instalable (ADR-0039), en un navegador de verdad: jsdom no tiene
 * service workers ni modo sin conexión.
 */
test.use({ locale: "es-AR", serviceWorkers: "allow" });

test("publica un manifest instalable con íconos que existen", async ({ request }) => {
  const response = await request.get("/manifest.webmanifest");
  expect(response.ok()).toBe(true);
  const manifest = (await response.json()) as { name: string; icons: { src: string }[] };
  expect(manifest.name).toBe("Rinde");

  for (const icon of manifest.icons) {
    const file = await request.get(icon.src);
    expect(file.ok(), icon.src).toBe(true);
    expect(file.headers()["content-type"], icon.src).toMatch(/^image\//);
  }
});

test("sin red abre igual, explica que no hay conexión y entra sola al volver", async ({
  page,
  context,
}) => {
  await mockSession(page);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Ver recorrido" })).toBeVisible();
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);

  // Solo se guardó código de la app: ninguna respuesta de la API.
  const guardado = await page.evaluate(async () => {
    const paths: string[] = [];
    for (const name of await caches.keys()) {
      const cache = await caches.open(name);
      for (const request of await cache.keys()) {
        paths.push(new URL(request.url).pathname);
      }
    }
    return paths;
  });
  expect(guardado).toContain("/");
  expect(guardado.filter((path) => path.startsWith("/api"))).toEqual([]);

  // La API simulada responde aunque el navegador esté sin red: se saca la
  // sesión para que el pedido salga a la red y falle, como en un celular.
  await page.unroute("**/api/auth/me");
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText("Sin conexión a internet")).toBeVisible();
  await expect(page.getByText(/Despertando el servidor/)).toHaveCount(0);

  await mockSession(page);
  await context.setOffline(false);
  await expect(page.getByRole("button", { name: "Ver recorrido" })).toBeVisible();

  // Si la red se corta con la app abierta, queda lo que se ve y un aviso.
  await context.setOffline(true);
  await expect(page.getByText(/Sin conexión: lo que ves puede no estar al día/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Ver recorrido" })).toBeVisible();
});
