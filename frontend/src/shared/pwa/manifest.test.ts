import { describe, expect, it } from "vitest";

import indexHtml from "../../../index.html?raw";
import manifestSource from "../../../public/manifest.webmanifest?raw";
import iconSvg from "../../../public/icons/icon.svg?raw";
import maskableSvg from "../../../public/icons/maskable.svg?raw";
import tokensCss from "../design/tokens.css?raw";

// El manifest, el HTML y el ícono no pueden leer variables CSS: llevan los
// colores escritos. Este test los ata a tokens.css (ADR-0006, ADR-0039).

interface ManifestIcon {
  src: string;
  sizes: string;
  purpose: string;
}

const manifest = JSON.parse(manifestSource) as {
  start_url: string;
  scope: string;
  display: string;
  background_color: string;
  theme_color: string;
  icons: ManifestIcon[];
};

const publicFiles = Object.keys(import.meta.glob("../../../public/icons/*")).map((path) =>
  path.replace("../../../public", ""),
);

function darkToken(name: string): string {
  const dark = tokensCss.slice(0, tokensCss.indexOf("\n}"));
  const match = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6});`).exec(dark);
  if (!match?.[1]) throw new Error(`Falta --${name}`);
  return match[1].toLowerCase();
}

describe("manifest de la app instalable", () => {
  const surface = darkToken("md-sys-color-surface");
  const primary = darkToken("md-sys-color-primary");

  it("usa el fondo del tema oscuro, el que se ve por defecto", () => {
    expect(manifest.background_color).toBe(surface);
    expect(manifest.theme_color).toBe(surface);
    expect(indexHtml).toContain(`<meta name="theme-color" content="${surface}" />`);
  });

  it("dibuja el ícono con los colores de la marca", () => {
    for (const svg of [iconSvg, maskableSvg]) {
      expect(svg).toContain(`fill="${surface}"`);
      expect(svg).toContain(`fill="${primary}"`);
    }
  });

  it("abre en su propia ventana, desde el inicio y sin salir del sitio", () => {
    expect(manifest).toMatchObject({ start_url: "/", scope: "/", display: "standalone" });
  });

  it("declara íconos que existen, con uno de 512 para recortar (maskable)", () => {
    for (const icon of manifest.icons) {
      expect(publicFiles, icon.src).toContain(icon.src);
    }
    expect(manifest.icons).toContainEqual(
      expect.objectContaining({ sizes: "512x512", purpose: "maskable" }),
    );
    expect(manifest.icons).toContainEqual(
      expect.objectContaining({ sizes: "192x192", purpose: "any" }),
    );
  });

  it("enlaza el manifest y los íconos desde la página", () => {
    expect(indexHtml).toContain('<link rel="manifest" href="/manifest.webmanifest" />');
    expect(indexHtml).toContain('href="/icons/apple-touch-icon.png"');
    expect(publicFiles).toContain("/icons/apple-touch-icon.png");
  });
});
