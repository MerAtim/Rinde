import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { expectNoA11yViolations } from "../../test/a11y";
import { stubLayout } from "../../test/layout";
import { Tour } from "./Tour";
import { type PreparedTourStep, prepareTour, type TourStep } from "./tourSteps";

const STEPS: TourStep[] = [
  { target: "menu", title: "El menú", body: "Desde acá cambiás de pantalla." },
  { target: "oculto", title: "Lo que no se ve", body: "No debería aparecer." },
  { target: "dolar", title: "El dólar", body: "Las cotizaciones del día." },
];

function Harness({ onClose }: { onClose: (completed: boolean) => void }) {
  const [tour, setTour] = useState<PreparedTourStep[] | null>(null);
  return (
    <>
      <nav data-tour="menu">Menú</nav>
      <div hidden>
        <div data-tour="oculto">Oculto</div>
      </div>
      <section data-tour="dolar">Dólar</section>
      <button
        type="button"
        onClick={() => {
          setTour(prepareTour(STEPS));
        }}
      >
        Empezar
      </button>
      {tour ? (
        <Tour
          steps={tour}
          onClose={(completed) => {
            onClose(completed);
            setTour(null);
          }}
        />
      ) : null}
    </>
  );
}

let layout: ReturnType<typeof stubLayout>;

beforeEach(() => {
  layout = stubLayout();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Recorrido guiado", () => {
  it("va paso a paso, saltea lo que no está a la vista y termina en Listo", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Harness onClose={onClose} />);

    await user.click(screen.getByRole("button", { name: "Empezar" }));

    const first = screen.getByRole("dialog", { name: "El menú" });
    expect(first).toHaveTextContent("Paso 1 de 2");
    expect(first).toHaveTextContent("Desde acá cambiás de pantalla.");
    // El primer paso no tiene Anterior.
    expect(screen.queryByRole("button", { name: "Anterior" })).not.toBeInTheDocument();
    expect(layout.scrollIntoView).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Siguiente" }));

    const last = screen.getByRole("dialog", { name: "El dólar" });
    expect(last).toHaveTextContent("Paso 2 de 2");
    // En el último ya no hay nada que saltear.
    expect(screen.queryByRole("button", { name: "Saltar" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Listo" }));

    expect(onClose).toHaveBeenCalledWith(true);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("Anterior vuelve al paso de antes", async () => {
    const user = userEvent.setup();
    render(<Harness onClose={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Empezar" }));
    await user.click(screen.getByRole("button", { name: "Siguiente" }));
    await user.click(screen.getByRole("button", { name: "Anterior" }));

    expect(screen.getByRole("dialog", { name: "El menú" })).toBeInTheDocument();
  });

  it("Saltar lo corta, y avisa que no se terminó", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Harness onClose={onClose} />);

    await user.click(screen.getByRole("button", { name: "Empezar" }));
    await user.click(screen.getByRole("button", { name: "Saltar" }));

    expect(onClose).toHaveBeenCalledWith(false);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("Esc lo corta, y el foco vuelve a donde estaba", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Harness onClose={onClose} />);

    await user.click(screen.getByRole("button", { name: "Empezar" }));
    expect(screen.getByRole("dialog", { name: "El menú" })).toContainElement(
      document.activeElement instanceof HTMLElement ? document.activeElement : null,
    );

    await user.keyboard("{Escape}");

    expect(onClose).toHaveBeenCalledWith(false);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Empezar" })).toHaveFocus();
    });
  });

  it("no tiene problemas de accesibilidad con el globo abierto", async () => {
    const user = userEvent.setup();
    render(<Harness onClose={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Empezar" }));
    await screen.findByRole("dialog", { name: "El menú" });

    await expectNoA11yViolations(document.body);
  });
});
