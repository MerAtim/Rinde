import { useTranslation } from "react-i18next";

import { LinkButton } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import styles from "./TourSection.module.css";
import { TOUR_REQUEST } from "./request";

/** Volver a ver el recorrido del inicio, para quien lo salteó o se olvidó dónde estaba algo. */
export function TourSection() {
  const { t } = useTranslation();

  return (
    <section className={cx(styles.section)} aria-labelledby="tour-section-title">
      <h2 id="tour-section-title" className={cx(styles.title)}>
        {t("tour.section.title")}
      </h2>
      <p className={cx(styles.text)}>{t("tour.section.description")}</p>
      <div>
        <LinkButton to="/" state={TOUR_REQUEST} variant="outlined" icon="explore">
          {t("tour.section.action")}
        </LinkButton>
      </div>
    </section>
  );
}
