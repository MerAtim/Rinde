import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { renderWithProviders } from "../../test/render";
import { ContentErrorBoundary } from "./ContentErrorBoundary";

function Broken(): never {
  throw new Error("Failed to fetch dynamically imported module");
}

describe("Límite de errores de la pantalla", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("si la pantalla falla avisa y ofrece recargar, en vez de dejarla vacía", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    const { container } = renderWithProviders(
      <ContentErrorBoundary>
        <Broken />
      </ContentErrorBoundary>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("No pudimos mostrar esta pantalla");
    await userEvent.setup().click(screen.getByRole("button", { name: "Recargar la página" }));

    expect(reload).toHaveBeenCalledOnce();
    await expectNoA11yViolations(container);
  });

  it("sin errores muestra la pantalla tal cual", () => {
    renderWithProviders(
      <ContentErrorBoundary>
        <p>Contenido</p>
      </ContentErrorBoundary>,
    );

    expect(screen.getByText("Contenido")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
