import { Component, type ErrorInfo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { Alert } from "../../shared/ui/Alert";
import { Button } from "../../shared/ui/Button";

/**
 * Atrapa los errores de la pantalla activa para que no desarmen toda la app.
 *
 * Sin esto, un error al dibujar (o al descargar una pantalla diferida) hace que
 * React desmonte el árbol completo y quede la pantalla vacía. Con el límite, la
 * barra y la navegación siguen y se ofrece recargar. React solo permite este
 * patrón con un componente de clase (no hay hook equivalente).
 *
 * El marco le pasa la ruta como `key`: al navegar a otra pantalla se vuelve a
 * intentar desde cero.
 */
export class ContentErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    // Queda en la consola del navegador para diagnosticar; no se envía a ningún lado.
    console.error(error, info.componentStack);
  }

  override render(): ReactNode {
    return this.state.failed ? <ContentError /> : this.props.children;
  }
}

function ContentError() {
  const { t } = useTranslation();
  return (
    <>
      <Alert>{t("nav.contentError")}</Alert>
      <div>
        <Button
          variant="outlined"
          onPress={() => {
            window.location.reload();
          }}
        >
          {t("nav.reload")}
        </Button>
      </div>
    </>
  );
}
