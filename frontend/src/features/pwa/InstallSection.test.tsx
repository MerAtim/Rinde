import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { listenForInstall } from "../../shared/pwa/install";
import { expectNoA11yViolations } from "../../test/a11y";
import { InstallSection } from "./InstallSection";

/** El evento que Chrome dispara cuando la app se puede instalar. */
function installPrompt(outcome: "accepted" | "dismissed") {
  const event = new Event("beforeinstallprompt", { cancelable: true });
  const prompt = vi.fn(() => Promise.resolve());
  Object.assign(event, { prompt, userChoice: Promise.resolve({ outcome }) });
  return { event, prompt };
}

describe("InstallSection", () => {
  let stop: () => void = () => undefined;

  afterEach(() => {
    stop();
  });

  it("sin pedido del navegador explica cómo instalarla desde el menú", async () => {
    stop = listenForInstall();
    const { container } = render(<InstallSection />);

    expect(screen.getByRole("heading", { name: "Instalar la app" })).toBeInTheDocument();
    expect(screen.getByText(/Tus datos no se guardan en el dispositivo/)).toBeInTheDocument();
    expect(screen.getByText(/Compartir y después Agregar a inicio/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    await expectNoA11yViolations(container);
  });

  it("con el pedido del navegador ofrece el botón y, si se acepta, la da por instalada", async () => {
    const user = userEvent.setup();
    stop = listenForInstall();
    render(<InstallSection />);
    const { event, prompt } = installPrompt("accepted");

    act(() => {
      window.dispatchEvent(event);
    });

    expect(event.defaultPrevented).toBe(true);
    await user.click(screen.getByRole("button", { name: "Instalar Rinde" }));

    expect(prompt).toHaveBeenCalledOnce();
    expect(await screen.findByText("Ya la estás usando instalada.")).toBeInTheDocument();
  });

  it("si se rechaza, el pedido no se puede repetir y queda el camino por el menú", async () => {
    const user = userEvent.setup();
    stop = listenForInstall();
    render(<InstallSection />);

    act(() => {
      window.dispatchEvent(installPrompt("dismissed").event);
    });
    await user.click(screen.getByRole("button", { name: "Instalar Rinde" }));

    expect(await screen.findByText(/Compartir y después Agregar a inicio/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("abierta como app no ofrece instalarla de nuevo", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn((query: string) => ({
        matches: query === "(display-mode: standalone)",
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    stop = listenForInstall();
    render(<InstallSection />);

    expect(screen.getByText("Ya la estás usando instalada.")).toBeInTheDocument();
  });
});
