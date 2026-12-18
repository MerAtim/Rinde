import { act } from "@testing-library/react";
import { vi } from "vitest";

/**
 * Simula que el navegador pierde o recupera la red: cambia navigator.onLine
 * y dispara el evento, como hace el navegador. El stub se restaura solo
 * (restoreMocks en vite.config.ts).
 */
export function setBrowserOnline(online: boolean): void {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(online);
  act(() => {
    window.dispatchEvent(new Event(online ? "online" : "offline"));
  });
}
