/**
 * Genera los PNG del ícono a partir de los SVG de public/icons (ADR-0039).
 *
 * Los SVG son la fuente: se editan ellos y se corre `npm run generate:icons`.
 * Los PNG se versionan porque Android e iOS los piden en tamaños fijos y el
 * build no debería depender de un navegador. Se dibujan con el Chromium de
 * Playwright, que ya está en el proyecto: no hace falta otra herramienta.
 */
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const ICONS = new URL("../public/icons/", import.meta.url);

/** Cada PNG: de qué SVG sale y de qué lado mide. */
const OUTPUTS = [
  { source: "icon.svg", file: "icon-192.png", size: 192 },
  { source: "icon.svg", file: "icon-512.png", size: 512 },
  { source: "maskable.svg", file: "maskable-512.png", size: 512 },
  // iOS no respeta la transparencia y redondea las esquinas por su cuenta.
  { source: "maskable.svg", file: "apple-touch-icon.png", size: 180 },
] as const;

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  for (const { source, file, size } of OUTPUTS) {
    const svg = await readFile(new URL(source, ICONS), "utf8");
    await page.setViewportSize({ width: size, height: size });
    const dataUrl = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
    await page.setContent(
      `<body style="margin:0"><img src="${dataUrl}" width="${String(size)}" height="${String(size)}"></body>`,
    );
    await page.screenshot({
      path: fileURLToPath(new URL(file, ICONS)),
      omitBackground: true,
    });
    console.log(`public/icons/${file}`);
  }
} finally {
  await browser.close();
}
