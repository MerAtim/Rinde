import { useLayoutEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { Dialog, Heading, Popover } from "react-aria-components";

import { Button } from "./Button";
import { cx } from "./cx";
import styles from "./Tour.module.css";
import { bringIntoView, type PreparedTourStep } from "./tourSteps";

interface TourProps {
  /** Lo que devolvió `prepareTour`, con al menos un paso. */
  steps: readonly PreparedTourStep[];
  /** `completed` es verdadero si llegó al último paso; falso si lo cortó antes. */
  onClose: (completed: boolean) => void;
}

/**
 * Recorrido guiado: oscurece la pantalla, deja a la vista una parte y explica
 * para qué sirve en un globo, de a un paso.
 *
 * Está hecho sobre el Popover de React Aria y no con una librería de
 * recorridos (docs/design-system.md): el globo es un diálogo con título, el
 * foco entra al abrirse y vuelve al cerrarse, Esc o tocar afuera lo cortan, y
 * el resto de la página queda oculto para el lector de pantalla mientras dura.
 *
 * Los pasos cuya parte no está en la pantalla se saltean solos (`prepareTour`):
 * el inicio sin cuentas no tiene filtros, y el recorrido no señala la nada.
 */
export function Tour({ steps, onClose }: TourProps) {
  const { t } = useTranslation();
  const [index, setIndex] = useState(0);
  const step = steps[index];
  const triggerRef = useMemo(() => ({ current: step?.element ?? null }), [step]);

  // Cada paso es un globo nuevo, así que el foco se devuelve a mano al
  // terminar: a lo que lo tenía antes de abrir, si sigue en la pantalla. En el
  // cuadro siguiente, cuando React Aria ya le devolvió la página al lector.
  useLayoutEffect(() => {
    const previous = document.activeElement;
    return () => {
      requestAnimationFrame(() => {
        if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
      });
    };
  }, []);

  if (!step) return null;

  const isLast = index === steps.length - 1;
  const go = (next: number) => {
    const target = steps[next];
    if (!target) return;
    bringIntoView(target);
    setIndex(next);
  };

  return (
    <>
      <Spotlight element={step.element} />
      <Popover
        // Un globo por paso: React Aria lo ubica de nuevo y el lector anuncia el título nuevo.
        key={index}
        triggerRef={triggerRef}
        isOpen
        onOpenChange={(isOpen) => {
          if (!isOpen) onClose(false);
        }}
        placement={step.placement ?? "bottom"}
        offset={16}
        containerPadding={16}
        className={cx(styles.popover)}
      >
        <Dialog className={cx(styles.dialog)}>
          <p className={cx(styles.progress)}>
            {t("tour.progress", { current: index + 1, total: steps.length })}
          </p>
          <Heading slot="title" className={cx(styles.title)}>
            {step.title}
          </Heading>
          <p className={cx(styles.body)}>{step.body}</p>
          <div className={cx(styles.actions)}>
            {isLast ? null : (
              <Button
                variant="text"
                onPress={() => {
                  onClose(false);
                }}
              >
                {t("tour.skip")}
              </Button>
            )}
            <span className={cx(styles.spacer)} />
            {index > 0 ? (
              <Button
                variant="text"
                onPress={() => {
                  go(index - 1);
                }}
              >
                {t("tour.back")}
              </Button>
            ) : null}
            <Button
              onPress={() => {
                if (isLast) {
                  onClose(true);
                } else {
                  go(index + 1);
                }
              }}
            >
              {isLast ? t("tour.done") : t("tour.next")}
            </Button>
          </div>
        </Dialog>
      </Popover>
    </>
  );
}

/**
 * El velo con un hueco sobre la parte señalada. Es solo visual (el globo dice
 * con palabras qué se señala) y no toma clics: tocar afuera lo cierra el
 * Popover, como cualquier otro globo.
 */
function Spotlight({ element }: { element: Element }) {
  const [rect, setRect] = useState<DOMRect | null>(null);

  useLayoutEffect(() => {
    const measure = () => {
      setRect(element.getBoundingClientRect());
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [element]);

  if (!rect) return null;

  return createPortal(
    <div
      className={cx(styles.spotlight)}
      aria-hidden="true"
      style={{ top: rect.top, left: rect.left, width: rect.width, height: rect.height }}
    />,
    document.body,
  );
}
