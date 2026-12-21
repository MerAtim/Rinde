import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { BATCH, mockSession, PLAN, RULE } from "./session";

/**
 * Cada pantalla entera pasa axe-core en un navegador de verdad.
 *
 * Los tests de componente ya corren axe, pero sobre jsdom: ahí no hay estilos,
 * así que el contraste de color queda afuera, y cada componente se mira suelto.
 * Acá se revisa la página armada, con el marco, la navegación y el CSS de
 * producción: el contraste en los dos temas, los landmarks (las regiones de la
 * página: encabezado, navegación, contenido), los títulos repetidos y los ids
 * duplicados entre componentes, que solo aparecen con todo junto.
 *
 * Las reglas son las de WCAG 2.2 niveles A y AA, el estándar que piden la
 * mayoría de las normas de accesibilidad. Se prueba el celular (barra de
 * navegación abajo) y el monitor (rail al costado), porque el marco cambia.
 *
 * Qué no cubre: se mira cada pantalla al abrirla, sin diálogos ni menús
 * abiertos (eso lo revisan los tests de componente), y solo en español, porque
 * el idioma cambia los textos pero no la estructura ni los colores. axe tampoco
 * reemplaza probar con teclado y lector de pantalla: encuentra cerca de la mitad
 * de los problemas de WCAG, los que se pueden detectar de forma automática.
 */

// La misma cuenta que lista mockSession.
const ACCOUNT = {
  id: "5c4b3a29-1807-4f6e-9d5c-4b3a29180706",
  name: "Caja de ahorro en dólares",
  kind: "bank",
  currency: "USD",
  created_at: "2026-09-17T13:00:00Z",
  archived_at: null,
};

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];

const CON_SESION = [
  "/",
  "/accounts",
  "/accounts/new",
  `/accounts/${ACCOUNT.id}`,
  "/transactions",
  "/transactions/new",
  "/transactions/import",
  `/imports/${BATCH.id}`,
  "/transfers/new",
  "/installments",
  "/installments/new",
  "/recurring",
  "/recurring/new",
  `/recurring/${RULE.id}`,
  "/budgets",
  "/budgets/new",
  "/budgets/6d5c4b3a-2918-4f07-8e6d-5c4b3a291807/edit",
  "/alerts",
  "/preferences",
];

const SIN_SESION = ["/login", "/signup", "/recover"];

const ANCHOS = [360, 1440];
const TEMAS = ["dark", "light"] as const;

test.use({ locale: "es-AR" });

for (const tema of TEMAS) {
  for (const ancho of ANCHOS) {
    test.describe(`tema ${tema} a ${String(ancho)} px`, () => {
      test.beforeEach(async ({ page }) => {
        await page.setViewportSize({ width: ancho, height: 900 });
        await page.addInitScript((elegido) => {
          localStorage.setItem("rinde.theme", elegido);
        }, tema);
        await mockSession(page);
        // Datos de las pantallas de detalle, que mockSession no cubre.
        await page.route(`**/api/accounts/${ACCOUNT.id}`, (route) =>
          route.fulfill({ json: ACCOUNT }),
        );
        await page.route(`**/api/recurring/${RULE.id}`, (route) => route.fulfill({ json: RULE }));
        await page.route(`**/api/installments/${PLAN.id}`, (route) =>
          route.fulfill({ json: PLAN }),
        );
      });

      for (const ruta of CON_SESION) {
        test(`${ruta} no tiene problemas de accesibilidad`, async ({ page }) => {
          await page.goto(ruta);
          await revisar(page);
        });
      }

      for (const ruta of SIN_SESION) {
        test(`${ruta} sin sesión no tiene problemas de accesibilidad`, async ({ page }) => {
          // La última ruta registrada gana: sin sesión, la API responde 401.
          await page.route("**/api/auth/me", (route) =>
            route.fulfill({ status: 401, json: { code: "NOT_AUTHENTICATED" } }),
          );
          await page.goto(ruta);
          await revisar(page);
        });
      }
    });
  }
}

async function revisar(page: import("@playwright/test").Page): Promise<void> {
  // La pantalla está lista cuando tiene su título; las tipografías cambian el
  // contraste efectivo y el tamaño del texto, así que también se esperan.
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.evaluate(() => document.fonts.ready);

  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  const detalle = violations.map(
    (violation) =>
      `${violation.id}: ${violation.help}\n` +
      violation.nodes.map((node) => `  ${node.target.join(" ")}`).join("\n"),
  );
  expect(detalle).toEqual([]);
}
