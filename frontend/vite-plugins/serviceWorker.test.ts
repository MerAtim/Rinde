import type { Rolldown } from "vite";

import { describe, expect, it } from "vitest";

import { precacheList, SERVICE_WORKER_FILE, STATIC_SHELL } from "./serviceWorker";

function chunk(
  fileName: string,
  options: { isEntry?: boolean; imports?: string[]; css?: string[] } = {},
): Rolldown.OutputChunk {
  return {
    type: "chunk",
    fileName,
    isEntry: options.isEntry ?? false,
    imports: options.imports ?? [],
    viteMetadata: { importedCss: new Set(options.css ?? []), importedAssets: new Set() },
  } as unknown as Rolldown.OutputChunk;
}

function asset(fileName: string): Rolldown.OutputAsset {
  return { type: "asset", fileName } as unknown as Rolldown.OutputAsset;
}

function bundleOf(
  ...outputs: (Rolldown.OutputChunk | Rolldown.OutputAsset)[]
): Rolldown.OutputBundle {
  return Object.fromEntries(outputs.map((output) => [output.fileName, output]));
}

describe("precacheList", () => {
  it("guarda la entrada, lo que importa, su CSS y la letra latina básica, pero no lo diferido", () => {
    const bundle = bundleOf(
      chunk(SERVICE_WORKER_FILE, { isEntry: true }),
      chunk("assets/index-a.js", {
        isEntry: true,
        imports: ["assets/vendor-b.js"],
        css: ["assets/index-a.css"],
      }),
      chunk("assets/vendor-b.js", { imports: ["assets/index-a.js"] }),
      chunk("assets/AccountsPage-c.js", { imports: ["assets/vendor-b.js"] }),
      asset("assets/lexend-latin-wght-normal-d.woff2"),
      asset("assets/lexend-latin-ext-wght-normal-e.woff2"),
      asset("assets/lexend-vietnamese-wght-normal-f.woff2"),
    );

    expect(precacheList(bundle)).toEqual([
      ...STATIC_SHELL,
      "/assets/index-a.css",
      "/assets/index-a.js",
      "/assets/lexend-latin-wght-normal-d.woff2",
      "/assets/vendor-b.js",
    ]);
  });

  it("falla si no encuentra la entrada de la app", () => {
    expect(() => precacheList(bundleOf(chunk(SERVICE_WORKER_FILE, { isEntry: true })))).toThrow(
      /entrada/,
    );
  });
});
