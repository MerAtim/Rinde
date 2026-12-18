import { vi } from "vitest";

/** Se ve todo lo que no está dentro de algo con `hidden`. */
function rectsOf(element: Element): DOMRectList {
  const rects = element.closest("[hidden]") ? [] : [new DOMRect(0, 0, 100, 40)];
  return Object.assign(rects, { item: (index: number) => rects[index] ?? null });
}

/**
 * jsdom no dibuja: no hay cajas, no se desplaza y no existe ResizeObserver.
 * El recorrido usa las tres cosas, así que se simulan. Un elemento "se ve" si
 * no está dentro de algo con `hidden`, que es como los tests marcan lo que no
 * está a la vista. Devuelve el espía de `scrollIntoView`.
 */
export function stubLayout() {
  vi.spyOn(Element.prototype, "getClientRects").mockImplementation(function (this: Element) {
    return rectsOf(this);
  });
  const scrollIntoView = vi.fn();
  Element.prototype.scrollIntoView = scrollIntoView;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe = vi.fn();
      unobserve = vi.fn();
      disconnect = vi.fn();
    },
  );
  return { scrollIntoView };
}
