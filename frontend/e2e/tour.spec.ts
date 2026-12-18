import { expect, test } from "@playwright/test";

import { mockSession } from "./session";

/**
 * El globo del recorrido tiene que entrar entero en la pantalla y no tapar lo
 * que señala, en el celular y en el monitor. jsdom no ubica nada (ADR-0013):
 * esto solo se ve en un navegador.
 *
 * Se recorren todos los pasos porque cada uno señala algo distinto, en otro
 * lugar: el menú (al costado o abajo), el inicio, el dólar y la barra de arriba.
 * A 768 px el dólar todavía no tiene lugar al costado: se señala su título.
 */
const ANCHOS = [360, 768, 1440];
const TOLERANCIA = 0.5; // Redondeos subpíxel del navegador.

test.use({ locale: "es-AR" });

for (const ancho of ANCHOS) {
  test(`a ${String(ancho)} px cada globo entra en la pantalla sin tapar lo que señala`, async ({
    page,
  }) => {
    await mockSession(page);
    await page.setViewportSize({ width: ancho, height: 800 });
    await page.goto("/");
    await page.getByRole("button", { name: "Ver recorrido" }).click();

    for (;;) {
      const globo = page.getByRole("dialog");
      await expect(globo).toBeVisible();
      const caja = await globo.boundingBox();
      if (!caja) throw new Error("El globo no tiene caja");
      expect(caja.x).toBeGreaterThanOrEqual(-TOLERANCIA);
      expect(caja.y).toBeGreaterThanOrEqual(-TOLERANCIA);
      expect(caja.x + caja.width).toBeLessThanOrEqual(ancho + TOLERANCIA);
      expect(caja.y + caja.height).toBeLessThanOrEqual(800 + TOLERANCIA);

      // El hueco del velo es la parte señalada: no se pisa con el globo.
      const hueco = await page.locator("[class*='spotlight']").boundingBox();
      if (!hueco) throw new Error("El velo no tiene hueco");
      const seTocan =
        caja.x < hueco.x + hueco.width - TOLERANCIA &&
        hueco.x < caja.x + caja.width - TOLERANCIA &&
        caja.y < hueco.y + hueco.height - TOLERANCIA &&
        hueco.y < caja.y + caja.height - TOLERANCIA;
      expect(seTocan, await globo.getByRole("heading").innerText()).toBe(false);

      const listo = globo.getByRole("button", { name: "Listo" });
      if (await listo.isVisible()) {
        await listo.click();
        break;
      }
      await globo.getByRole("button", { name: "Siguiente" }).click();
    }

    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(
      page.getByText("Lo volvés a ver cuando quieras desde Configuración."),
    ).toBeFocused();
  });
}
