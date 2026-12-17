import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { mockApi } from "../../test/api";
import { jsonResponse, renderWithProviders } from "../../test/render";
import { anAccount } from "../accounts/fixtures";
import { aBudgetMonth } from "../budgets/fixtures";
import { aHistoryPage, aTransaction } from "../transactions/fixtures";
import { FirstSteps } from "./FirstSteps";

const SESSION = { username: "lucia", demo_expires_at: null, two_factor_enabled: false };

function routes({
  accounts = [] as unknown[],
  movements = [] as ReturnType<typeof aTransaction>[],
  budgets = aBudgetMonth({ budgets: [] }),
} = {}) {
  return {
    "GET /api/auth/me": jsonResponse(200, SESSION),
    "GET /api/accounts?include_archived=true": jsonResponse(200, accounts),
    "GET /api/history?limit=1": jsonResponse(200, aHistoryPage(movements)),
    "GET /api/budgets": jsonResponse(200, budgets),
  };
}

function stepOf(card: HTMLElement, index: number): HTMLElement {
  const step = within(card).getAllByRole("listitem")[index];
  if (!step) throw new Error(`No hay paso ${String(index + 1)}`);
  return step;
}

afterEach(() => {
  localStorage.clear();
});

describe("Primeros pasos", () => {
  it("sin nada cargado, el primer paso es abrir una cuenta y es el único con botón", async () => {
    mockApi(routes());
    const { container } = renderWithProviders(<FirstSteps />);

    const card = await screen.findByRole("region", { name: "Primeros pasos" });
    expect(card).toHaveTextContent("Llevás 0 de 3");
    expect(within(card).getAllByRole("listitem")).toHaveLength(3);
    expect(within(stepOf(card, 0)).getByRole("link", { name: "Abrir una cuenta" })).toHaveAttribute(
      "href",
      "/accounts/new",
    );
    // Los pasos que todavía no tocan no ofrecen acciones: se hace de a uno.
    expect(within(stepOf(card, 1)).queryByRole("link")).not.toBeInTheDocument();
    expect(within(stepOf(card, 2)).queryByRole("link")).not.toBeInTheDocument();

    await expectNoA11yViolations(container);
  });

  it("con una cuenta, marca el paso hecho y ofrece registrar o importar", async () => {
    mockApi(routes({ accounts: [anAccount()] }));
    renderWithProviders(<FirstSteps />);

    const card = await screen.findByRole("region", { name: "Primeros pasos" });
    expect(card).toHaveTextContent("Llevás 1 de 3");
    const account = stepOf(card, 0);
    const movement = stepOf(card, 1);
    // Hecho se lee también con palabras, no solo con el tilde.
    expect(account).toHaveTextContent("Abrí una cuenta: hecho");
    expect(within(movement).getByRole("link", { name: "Registrar un movimiento" })).toHaveAttribute(
      "href",
      "/transactions/new",
    );
    expect(within(movement).getByRole("link", { name: "Importar un resumen" })).toHaveAttribute(
      "href",
      "/transactions/import",
    );
  });

  it("con los tres pasos hechos desaparece", async () => {
    const fetchMock = mockApi(
      routes({ accounts: [anAccount()], movements: [aTransaction()], budgets: aBudgetMonth() }),
    );
    const { container } = renderWithProviders(<FirstSteps fallback={<p>afuera</p>} />);

    // Con todo respondido no queda ni la lista ni lo de reemplazo.
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(4);
    });
    await waitFor(() => {
      expect(container).toBeEmptyDOMElement();
    });
  });

  it("ocultarla la saca y queda oculta para ese usuario", async () => {
    mockApi(routes());
    const user = userEvent.setup();
    const { unmount } = renderWithProviders(
      <FirstSteps fallback={<a href="/accounts/new">Abrir una cuenta</a>} />,
    );

    await user.click(await screen.findByRole("button", { name: "Ocultar" }));

    expect(screen.queryByRole("region", { name: "Primeros pasos" })).not.toBeInTheDocument();
    // Queda el camino de antes: nadie se queda sin cómo empezar.
    expect(screen.getByRole("link", { name: "Abrir una cuenta" })).toBeInTheDocument();
    expect(localStorage.getItem("rinde:first-steps-hidden:v1:lucia")).toBe("true");

    unmount();
    renderWithProviders(<FirstSteps fallback={<p>oculta</p>} />);
    expect(await screen.findByText("oculta")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Primeros pasos" })).not.toBeInTheDocument();
  });

  it("si no se puede saber qué falta, muestra lo de antes", async () => {
    mockApi({ ...routes(), "GET /api/budgets": jsonResponse(500, { code: "INTERNAL_ERROR" }) });
    renderWithProviders(<FirstSteps fallback={<p>camino de antes</p>} />);

    expect(await screen.findByText("camino de antes")).toBeInTheDocument();
  });
});
