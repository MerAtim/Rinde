import { useTranslation } from "react-i18next";

import { promptInstall, useInstallState } from "../../shared/pwa/install";
import { Button } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import styles from "./InstallSection.module.css";

/**
 * Instalar Rinde como app (ADR-0039). El botón aparece solo donde el navegador
 * ofrece instalarla; en el resto (Safari, Firefox) se explica el camino por el
 * menú, porque esos navegadores no dejan abrir el diálogo desde la página.
 */
export function InstallSection() {
  const { t } = useTranslation();
  const state = useInstallState();

  return (
    <section className={cx(styles.section)} aria-labelledby="install-section-title">
      <h2 id="install-section-title" className={cx(styles.title)}>
        {t("pwa.install.title")}
      </h2>
      <p className={cx(styles.text)}>{t("pwa.install.description")}</p>
      {state === "available" ? (
        <div>
          <Button
            variant="outlined"
            icon="download"
            onPress={() => {
              void promptInstall();
            }}
          >
            {t("pwa.install.action")}
          </Button>
        </div>
      ) : (
        <p className={cx(styles.text)}>
          {state === "installed" ? t("pwa.install.installed") : t("pwa.install.manual")}
        </p>
      )}
    </section>
  );
}
