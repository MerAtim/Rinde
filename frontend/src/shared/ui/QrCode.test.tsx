import { render, screen } from "@testing-library/react";
import { encode } from "uqr";
import { describe, expect, it } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { QrCode } from "./QrCode";

const VALUE = "otpauth://totp/Rinde:mechi?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ&issuer=Rinde";

describe("QrCode", () => {
  it("es una imagen con nombre para quien no la ve", async () => {
    const { container } = render(<QrCode value={VALUE} label="Código QR de prueba" />);

    expect(screen.getByRole("img", { name: "Código QR de prueba" })).toBeInTheDocument();
    await expectNoA11yViolations(container);
  });

  it("dibuja cada módulo oscuro, con cuatro de margen alrededor", () => {
    const { container } = render(<QrCode value={VALUE} label="Código QR de prueba" />);
    const expected = encode(VALUE, { ecc: "M", border: 4 });
    const dark = expected.data.flat().filter(Boolean).length;

    const svg = container.querySelector("svg");
    const path = container.querySelector("path")?.getAttribute("d") ?? "";
    expect(svg).toHaveAttribute("viewBox", `0 0 ${String(expected.size)} ${String(expected.size)}`);
    expect(path.match(/M/g)).toHaveLength(dark);
    // La zona de silencio queda vacía: ningún módulo arranca en las primeras cuatro filas.
    expect(path).not.toMatch(/M\d+ [0-3]h/);
  });
});
