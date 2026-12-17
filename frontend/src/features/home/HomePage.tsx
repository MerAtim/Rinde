import { cx } from "../../shared/ui/cx";
import { Dashboard } from "../dashboard/Dashboard";
import { HealthStatus } from "../health/HealthStatus";
import { RatesPanel } from "../rates/RatesPanel";
import styles from "./HomePage.module.css";

/** El inicio: primero el resumen propio; después, el dólar del día como contexto. */
export function HomePage() {
  return (
    // data-width="full": el marco deja que el inicio use todo el ancho (ver AppShell.module.css).
    <div className={cx(styles.page)} data-width="full">
      <Dashboard />
      <div className={cx(styles.context)}>
        <RatesPanel />
        <HealthStatus />
      </div>
    </div>
  );
}
