import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";

import { readFlag, writeFlag } from "../../shared/storage/flags";
import { Button } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import { Icon } from "../../shared/ui/Icon";
import { Tour } from "../../shared/ui/Tour";
import { type PreparedTourStep, prepareTour, type TourStep } from "../../shared/ui/tourSteps";
import { useMediaQuery } from "../../shared/ui/useMediaQuery";
import { useAccounts } from "../accounts/useAccounts";
import { useSession } from "../auth/useSession";
import styles from "./HomeTour.module.css";
import { tourRequested } from "./request";

// Ver shared/storage/flags.ts. Si cambian las paradas, se sube la versión.
const SEEN_KEY_PREFIX = "rinde:tour-seen:v1:";

/**
 * El recorrido por el inicio para quien no sabe dónde está cada cosa. Se
 * ofrece una vez, no se impone: la invitación se puede rechazar, y desde
 * Configuración se vuelve a ver cuando se quiera.
 *
 * Complementa a los primeros pasos: el recorrido contesta "¿dónde está cada
 * cosa?", y los primeros pasos "¿qué hago ahora?".
 */
export function HomeTour() {
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  const session = useSession();
  const accounts = useAccounts(true);
  // El mismo corte que la navegación: arriba de 600 px es un riel al costado.
  const isWide = useMediaQuery("(min-width: 600px)");
  // La tabla del dólar es alta: solo con lugar al costado se señala entera.
  // Más angosto, el globo la taparía, y se señala solo su título.
  const hasSideRoom = useMediaQuery("(min-width: 1024px)");
  const seenKey = session.data ? SEEN_KEY_PREFIX + session.data.username : null;
  const [dismissed, setDismissed] = useState(false);
  const [tour, setTour] = useState<PreparedTourStep[] | null>(null);
  const requested = tourRequested(location.state);

  // Al cerrar, la invitación (o el botón de Configuración) ya no está: el
  // foco va a una nota que dice dónde volver a verlo, y no se pierde.
  const noteRef = useRef<HTMLParagraphElement>(null);
  const [noted, setNoted] = useState(false);
  const close = useCallback(() => {
    setTour(null);
    setDismissed(true);
    setNoted(true);
    if (seenKey) writeFlag(seenKey);
  }, [seenKey]);
  useEffect(() => {
    if (noted) noteRef.current?.focus();
  }, [noted]);

  const steps: TourStep[] = [
    {
      target: "navigation",
      title: t("tour.steps.navigation.title"),
      body: t("tour.steps.navigation.body"),
      placement: isWide ? "end" : "top",
    },
    {
      target: "net-worth",
      title: t("tour.steps.netWorth.title"),
      body: t("tour.steps.netWorth.body"),
    },
    {
      target: "filters",
      title: t("tour.steps.filters.title"),
      body: t("tour.steps.filters.body"),
    },
    {
      target: hasSideRoom ? "rates" : "rates-heading",
      title: t("tour.steps.rates.title"),
      body: t("tour.steps.rates.body"),
      placement: hasSideRoom ? "end" : "bottom",
    },
    { target: "alerts", title: t("tour.steps.alerts.title"), body: t("tour.steps.alerts.body") },
    {
      target: "settings",
      title: t("tour.steps.settings.title"),
      body: t("tour.steps.settings.body"),
    },
  ];

  const start = () => {
    const prepared = prepareTour(steps);
    if (prepared.length > 0) setTour(prepared);
  };

  // Pedido desde Configuración: arranca en el cuadro siguiente al que el
  // inicio dibujó lo que se señala, y el pedido se borra del historial para
  // que recargar no lo repita.
  const startRef = useRef(start);
  useLayoutEffect(() => {
    startRef.current = start;
  });
  useEffect(() => {
    if (!requested || !accounts.isFetched) return;
    const frame = requestAnimationFrame(() => {
      startRef.current();
      void navigate(location.pathname + location.search, { replace: true, state: null });
    });
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [requested, accounts.isFetched, navigate, location.pathname, location.search]);

  const invite = Boolean(seenKey) && !dismissed && !tour && !readFlag(seenKey);

  return (
    <>
      {invite ? (
        <section className={cx(styles.invite)} aria-labelledby="tour-invite-title">
          <Icon name="explore" size={24} />
          <div className={cx(styles.text)}>
            <h2 id="tour-invite-title" className={cx(styles.title)}>
              {t("tour.invite.title")}
            </h2>
            <p className={cx(styles.body)}>{t("tour.invite.body")}</p>
          </div>
          <div className={cx(styles.actions)}>
            <Button variant="text" onPress={close}>
              {t("tour.invite.dismiss")}
            </Button>
            <Button variant="tonal" onPress={start}>
              {t("tour.invite.start")}
            </Button>
          </div>
        </section>
      ) : null}
      {noted && !tour ? (
        <p ref={noteRef} tabIndex={-1} className={cx(styles.note)}>
          {t("tour.note")}
        </p>
      ) : null}
      {tour ? <Tour steps={tour} onClose={close} /> : null}
    </>
  );
}
