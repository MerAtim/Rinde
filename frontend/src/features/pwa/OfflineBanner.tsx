import { useTranslation } from "react-i18next";

import { useOnline } from "../../shared/pwa/useOnline";
import { cx } from "../../shared/ui/cx";
import { Icon } from "../../shared/ui/Icon";
import styles from "./OfflineBanner.module.css";

/**
 * Aviso mientras no hay red (ADR-0039): lo que está en pantalla quedó de antes
 * y nada llega al servidor hasta que vuelva. Se anuncia como estado, sin
 * interrumpir lo que se está leyendo.
 */
export function OfflineBanner() {
  const { t } = useTranslation();
  const online = useOnline();

  return (
    <div role="status" className={cx(styles.region)}>
      {online ? null : (
        <p className={cx(styles.banner)}>
          <Icon name="cloud-off" size={20} />
          <span>{t("pwa.offline")}</span>
        </p>
      )}
    </div>
  );
}
