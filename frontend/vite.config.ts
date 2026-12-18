import react from "@vitejs/plugin-react";
import svgr from "vite-plugin-svgr";
import { defineConfig } from "vitest/config";

import { serviceWorker } from "./vite-plugins/serviceWorker.ts";

export default defineConfig({
  // svgr convierte cada ícono en un componente: solo se empaquetan los que se importan.
  // serviceWorker compila sw/ como /sw.js con la lista de la cáscara (ADR-0039).
  plugins: [react(), svgr(), serviceWorker()],
  build: {
    // Vite incrusta como data: los recursos chicos, y la CSP (font-src 'self')
    // bloquea una fuente incrustada: las tipografías siempre van como archivo
    // (ADR-0010). El resto conserva el límite por omisión.
    assetsInlineLimit: (filePath) => (/\.woff2?$/.test(filePath) ? false : undefined),
  },
  server: {
    // En desarrollo, /api va al backend local: mismo origen que en producción, sin CORS.
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    restoreMocks: true,
    unstubGlobals: true,
    // material-color-utilities importa sus módulos sin extensión .js: Node no los
    // resuelve, así que Vite los procesa igual que en el build.
    server: { deps: { inline: ["@material/material-color-utilities"] } },
    // Vitest devuelve vacío todo CSS que no figure acá; tokens.test.ts necesita leer los tokens.
    css: { include: [/shared\/design\/tokens\.css/] },
    // Dos entornos: la app corre en el navegador (jsdom) y el Worker en el servidor (node).
    projects: [
      {
        extends: true,
        test: {
          name: "app",
          include: ["src/**/*.test.{ts,tsx}"],
          environment: "jsdom",
          setupFiles: ["./src/test/setup.ts"],
        },
      },
      {
        extends: true,
        test: {
          name: "worker",
          include: ["worker/**/*.test.ts"],
          environment: "node",
        },
      },
      {
        extends: true,
        test: {
          name: "service-worker",
          include: ["sw/**/*.test.ts", "vite-plugins/**/*.test.ts"],
          environment: "node",
        },
      },
    ],
  },
});
