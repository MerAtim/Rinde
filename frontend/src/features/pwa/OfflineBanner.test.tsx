import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { setBrowserOnline } from "../../test/network";
import { OfflineBanner } from "./OfflineBanner";

describe("OfflineBanner", () => {
  it("aparece al perder la red y se va al volver, dentro de una región que se anuncia", async () => {
    const { container } = render(<OfflineBanner />);
    const region = screen.getByRole("status");
    expect(region).toBeEmptyDOMElement();

    setBrowserOnline(false);

    expect(region).toHaveTextContent(
      /Sin conexión: lo que ves puede no estar al día y no se guarda nada/,
    );
    await expectNoA11yViolations(container);

    setBrowserOnline(true);

    expect(region).toBeEmptyDOMElement();
  });
});
