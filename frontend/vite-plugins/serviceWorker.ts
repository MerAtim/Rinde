import { createHash } from "node:crypto";

import type { Plugin, Rolldown } from "vite";

type OutputBundle = Rolldown.OutputBundle;
type OutputChunk = Rolldown.OutputChunk;

/**
 * Compila el service worker (sw/index.ts) como /sw.js junto con la app y le
 * escribe la lista de archivos de la cáscara (ADR-0039).
 *
 * Se resuelve acá y no con vite-plugin-pwa: esa herramienta suma unos 340
 * paquetes, con avisos de seguridad abiertos, para algo que son dos reemplazos
 * de texto. El service worker queda escrito a mano y a la vista.
 */
export const SERVICE_WORKER_FILE = "sw.js";
const SOURCE = "sw/index.ts";
const PRECACHE_TOKEN = "__RINDE_PRECACHE__";
const VERSION_TOKEN = "__RINDE_SW_VERSION__";

/** Archivos de public/ que la cáscara necesita para arrancar sin red. */
const LATIN_FONT = /-latin-(?!ext-).*\.woff2$/;

export const STATIC_SHELL = ["/", "/theme-init.js", "/manifest.webmanifest", "/icons/icon.svg"];

/**
 * Lo que la página de inicio carga de entrada: el chunk principal, los que
 * importa de forma estática (no las pantallas diferidas, que se guardan al
 * usarse), su CSS y las tipografías del alfabeto latino básico, para que la
 * pantalla sin conexión se vea con la letra de siempre. Los demás alfabetos
 * (latin-ext, vietnamita...) se guardan si el navegador llega a pedirlos.
 */
export function precacheList(bundle: OutputBundle): string[] {
  const chunks = new Map<string, OutputChunk>();
  for (const output of Object.values(bundle)) {
    if (output.type === "chunk") {
      chunks.set(output.fileName, output);
    }
  }
  const entry = [...chunks.values()].find(
    (chunk) => chunk.isEntry && chunk.fileName !== SERVICE_WORKER_FILE,
  );
  if (!entry) {
    throw new Error("No se encontró el chunk de entrada de la app");
  }

  const files = new Set<string>();
  const pending = [entry];
  for (let chunk = pending.pop(); chunk; chunk = pending.pop()) {
    if (files.has(chunk.fileName)) {
      continue;
    }
    files.add(chunk.fileName);
    for (const css of chunk.viteMetadata?.importedCss ?? []) {
      files.add(css);
    }
    for (const imported of chunk.imports) {
      const next = chunks.get(imported);
      if (next) {
        pending.push(next);
      }
    }
  }
  for (const output of Object.values(bundle)) {
    if (output.type === "asset" && LATIN_FONT.test(output.fileName)) {
      files.add(output.fileName);
    }
  }
  return [...STATIC_SHELL, ...[...files].sort().map((file) => `/${file}`)];
}

export function serviceWorker(): Plugin {
  return {
    name: "rinde:service-worker",
    apply: "build",
    buildStart() {
      this.emitFile({ type: "chunk", id: SOURCE, fileName: SERVICE_WORKER_FILE });
    },
    generateBundle(_options, bundle) {
      const worker = Object.values(bundle).find(
        (output) => output.fileName === SERVICE_WORKER_FILE,
      );
      if (worker?.type !== "chunk") {
        throw new Error(`Falta ${SERVICE_WORKER_FILE} en el build`);
      }
      // Se registra como script clásico (Firefox recién admite módulos en
      // service workers): no puede importar ni exportar nada.
      if (worker.imports.length > 0 || worker.exports.length > 0) {
        throw new Error(`${SERVICE_WORKER_FILE} tiene que quedar en un solo archivo sin módulos`);
      }
      for (const token of [PRECACHE_TOKEN, VERSION_TOKEN]) {
        if (!worker.code.includes(token)) {
          throw new Error(`${SERVICE_WORKER_FILE} perdió el marcador ${token}`);
        }
      }
      const files = precacheList(bundle);
      const version = createHash("sha256").update(files.join("\n")).digest("hex").slice(0, 16);
      worker.code = worker.code
        .replaceAll(PRECACHE_TOKEN, JSON.stringify(files))
        .replaceAll(VERSION_TOKEN, JSON.stringify(version));
    },
  };
}
