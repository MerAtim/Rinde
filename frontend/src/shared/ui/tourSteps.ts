import type { PopoverProps } from "react-aria-components";

/** Los pasos del recorrido (Tour.tsx) y cómo se buscan en la pantalla. */

export interface TourStep {
  /** El valor de `data-tour` de la parte de la pantalla que se señala. */
  target: string;
  title: string;
  body: string;
  placement?: PopoverProps["placement"];
}

export interface PreparedTourStep extends TourStep {
  element: Element;
}

function findTarget(target: string): Element | null {
  const element = document.querySelector(`[data-tour="${target}"]`);
  // Sin cajas no se ve (display: none, o la pantalla no lo muestra): no se señala.
  return element && element.getClientRects().length > 0 ? element : null;
}

/** Lleva la parte señalada a la vista. Sin animación: el globo se ubica en el mismo cuadro. */
export function bringIntoView(step: PreparedTourStep): void {
  step.element.scrollIntoView({ block: "center", inline: "nearest" });
}

/**
 * Se llama al pedir el recorrido, antes de mostrarlo: busca en la pantalla lo
 * que señala cada paso, descarta lo que no está y lleva el primero a la vista.
 * Los pasos siguientes se llevan a la vista al tocar Siguiente o Anterior, así
 * el globo y el velo se ubican siempre sobre la parte ya quieta.
 */
export function prepareTour(steps: readonly TourStep[]): PreparedTourStep[] {
  const prepared = steps.flatMap((step) => {
    const element = findTarget(step.target);
    return element ? [{ ...step, element }] : [];
  });
  const [first] = prepared;
  if (first) bringIntoView(first);
  return prepared;
}
