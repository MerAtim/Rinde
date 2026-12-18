import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { mockApi } from "../../test/api";
import { stubLayout } from "../../test/layout";
import { jsonResponse, renderWithProviders } from "../../test/render";
import { anAccount } from "../accounts/fixtures";
import { HomeTour } from "./HomeTour";
import { TourSection } from "./TourSection";

const SESSION = { username: "lucia", demo_expires_at: null, two_factor_enabled: false };
const SEEN_KEY = "rinde:tour-seen:v1:lucia";

function routes() {
  return {
    "GET /api/auth/me": jsonResponse(200, SESSION),
    "GET /api/accounts?include_archived=true": jsonResponse(200, [anAccount()]),
  };
}

/** Lo que el recorrido señala en el inicio de verdad, sin el resto de la pantalla. */
function Targets() {
  return (
    <>
      <nav data-tour="navigation">Menú</nav>
      <section data-tour="net-worth">Patrimonio</section>
      <section data-tour="rates">Dólar</section>
    </>
  );
}

function LocationState() {
  const location = useLocation();
  return <output data-testid="state">{JSON.stringify(location.state)}</output>;
}

beforeEach(() => {
  stubLayout();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Recorrido del inicio", () => {
  it("la primera vez lo ofrece, y Ahora no lo guarda para no volver a ofrecerlo", async () => {
    const user = userEvent.setup();
    mockApi(routes());
    const { container, unmount } = renderWithProviders(
      <>
        <HomeTour />
        <Targets />
      </>,
    );

    const invite = await screen.findByRole("region", { name: "¿Primera vez en Rinde?" });
    await expectNoA11yViolations(container);

    await user.click(screen.getByRole("button", { name: "Ahora no" }));

    expect(invite).not.toBeInTheDocument();
    expect(localStorage.getItem(SEEN_KEY)).toBe("true");
    // Dice dónde volver a verlo, y el foco no se pierde.
    expect(screen.getByText(/desde Configuración/)).toHaveFocus();

    unmount();
    mockApi(routes());
    renderWithProviders(<HomeTour />);
    await waitFor(() => {
      expect(screen.queryByRole("region")).not.toBeInTheDocument();
    });
  });

  it("Ver recorrido arranca por la navegación y saltea lo que no está", async () => {
    const user = userEvent.setup();
    mockApi(routes());
    renderWithProviders(
      <>
        <HomeTour />
        <Targets />
      </>,
    );

    await user.click(await screen.findByRole("button", { name: "Ver recorrido" }));

    // Sin filtros, alertas ni configuración en esta pantalla: quedan tres pasos.
    expect(screen.getByRole("dialog", { name: "Tus pantallas" })).toHaveTextContent("Paso 1 de 3");

    await user.click(screen.getByRole("button", { name: "Siguiente" }));
    await user.click(screen.getByRole("button", { name: "Siguiente" }));
    await user.click(screen.getByRole("button", { name: "Listo" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(localStorage.getItem(SEEN_KEY)).toBe("true");
    await waitFor(() => {
      expect(screen.getByText(/desde Configuración/)).toHaveFocus();
    });
  });

  it("desde Configuración se vuelve a ver, aunque ya lo haya visto", async () => {
    const user = userEvent.setup();
    localStorage.setItem(SEEN_KEY, "true");
    mockApi(routes());
    renderWithProviders(
      <Routes>
        <Route path="/preferences" element={<TourSection />} />
        <Route
          path="/"
          element={
            <>
              <HomeTour />
              <Targets />
              <LocationState />
            </>
          }
        />
      </Routes>,
      { route: "/preferences" },
    );

    await user.click(screen.getByRole("link", { name: "Ver recorrido" }));

    expect(await screen.findByRole("dialog", { name: "Tus pantallas" })).toBeInTheDocument();
    // No hay invitación: ya lo había visto.
    expect(
      screen.queryByRole("region", { name: "¿Primera vez en Rinde?" }),
    ).not.toBeInTheDocument();
    // El pedido se borra del historial: recargar no lo vuelve a abrir.
    await waitFor(() => {
      expect(screen.getByTestId("state")).toHaveTextContent("null");
    });
  });
});
