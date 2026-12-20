import { expect, test } from "@playwright/test";

import { mockSession } from "./session";

/**
 * Las tarjetas de tipo de cuenta quedan parejas.
 *
 * Esto existe por cómo se veía antes: el grupo tenía 4 columnas fijas en un
 * formulario de 44rem, así que las 5 opciones quedaban 4 arriba y 1 sola
 * abajo, con el texto partido en tres renglones y cada tarjeta de un alto
 * distinto. jsdom no mide nada, así que solo un navegador de verdad lo ve.
 *
 * La invariante: en cada fila, todas las tarjetas tienen el mismo alto, y con
 * lugar suficiente las 5 entran en una sola fila. Se prueban los dos idiomas
 * porque el alto depende del texto.
 */

const TOLERANCIA = 0.5; // Redondeos subpíxel del navegador.

// 1440: entran todas en una fila. 900: tres columnas. 360: dos columnas.
const ANCHOS = [
  { ancho: 1440, filas: 1 },
  { ancho: 900, filas: 2 },
  { ancho: 360, filas: 3 },
];

const IDIOMAS = [
  { locale: "es-AR", grupo: "Tipo de cuenta" },
  { locale: "en-US", grupo: "Account type" },
] as const;

for (const { locale, grupo: nombreDelGrupo } of IDIOMAS) {
  test.describe(`en ${locale}`, () => {
    test.use({ locale });

    for (const { ancho, filas } of ANCHOS) {
      test(`a ${String(ancho)} px las tarjetas ocupan ${String(filas)} fila(s) del mismo alto`, async ({
        page,
      }) => {
        await page.setViewportSize({ width: ancho, height: 900 });
        await mockSession(page);
        await page.goto("/accounts/new");

        const grupo = page.getByRole("radiogroup", { name: nombreDelGrupo });
        await expect(grupo.getByRole("radio")).toHaveCount(5);
        // La tipografía propia cambia el alto del texto: sin esperarla se mide
        // la de reserva.
        await page.evaluate(() => document.fonts.ready);

        // Cada radio vive dentro de su tarjeta: se mide la caja de la tarjeta,
        // que es el hijo directo de la celda de la grilla.
        const tarjetas = await grupo.getByRole("radio").evaluateAll((radios) =>
          radios.map((radio) => {
            const celda = radio.closest("[role=radiogroup] > div > *");
            const tarjeta = celda?.firstElementChild ?? radio;
            const caja = tarjeta.getBoundingClientRect();
            return { top: caja.top, height: caja.height };
          }),
        );

        const porFila = new Map<number, number[]>();
        for (const { top, height } of tarjetas) {
          const fila = [...porFila.keys()].find((clave) => Math.abs(clave - top) <= TOLERANCIA);
          porFila.set(fila ?? top, [...(porFila.get(fila ?? top) ?? []), height]);
        }

        expect(porFila.size).toBe(filas);
        for (const altos of porFila.values()) {
          expect(Math.max(...altos) - Math.min(...altos)).toBeLessThanOrEqual(TOLERANCIA);
        }
      });
    }
  });
}
