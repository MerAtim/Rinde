/**
 * Pedir el recorrido desde otra pantalla: viaja en el estado del historial,
 * como los avisos de shared/navigation/announcement.ts, y no en la dirección,
 * que en el inicio guarda solo los filtros (ADR-0020).
 */
export interface TourRequestState {
  tour: true;
}

export const TOUR_REQUEST: TourRequestState = { tour: true };

/** El estado del historial puede venir de cualquier lado: se valida antes de usarlo. */
export function tourRequested(state: unknown): boolean {
  return typeof state === "object" && state !== null && "tour" in state && state.tour === true;
}
