import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, LinkButton } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import { Icon } from "../../shared/ui/Icon";
import { useAccounts } from "../accounts/useAccounts";
import { useSession } from "../auth/useSession";
import { useBudgets } from "../budgets/useBudgets";
import { useHistory } from "../transactions/useTransactions";
import styles from "./FirstSteps.module.css";

type StepId = "account" | "movement" | "budget";

const STEPS: readonly StepId[] = ["account", "movement", "budget"];

// Versionada y por usuario: en una compu compartida, ocultarla en una cuenta no
// la oculta en otra, y si la lista cambia se puede volver a mostrar.
const HIDDEN_KEY_PREFIX = "rinde:first-steps-hidden:v1:";

function readHidden(key: string | null): boolean {
  if (!key) return false;
  try {
    return localStorage.getItem(key) === "true";
  } catch {
    // Sin almacenamiento (navegación privada estricta): se muestra, nada más.
    return false;
  }
}

function writeHidden(key: string): void {
  try {
    localStorage.setItem(key, "true");
  } catch {
    // Si no se puede guardar, se oculta igual mientras dure la pantalla.
  }
}

/**
 * Los primeros pasos de alguien que recién entra: abrir una cuenta, registrar
 * un movimiento y poner un presupuesto. Con eso el inicio ya contesta si rinde
 * el sueldo.
 *
 * Lo hecho sale de los datos de verdad, no de una marca aparte: si alguien
 * importa movimientos o borra su único presupuesto, la lista lo refleja. Solo
 * el paso que toca tiene botón, para que se haga de a uno. Al completar los
 * tres desaparece sola; ocultarla antes queda guardado en el navegador.
 *
 * `fallback` es lo que se muestra si la persona la ocultó.
 */
export function FirstSteps({ fallback = null }: { fallback?: ReactNode }) {
  const { t } = useTranslation();
  const session = useSession();
  // Las archivadas también cuentan: la persona ya sabe abrir una cuenta.
  const accounts = useAccounts(true);
  const history = useHistory({ limit: 1 });
  const budgets = useBudgets(null);
  const hiddenKey = session.data ? HIDDEN_KEY_PREFIX + session.data.username : null;
  // La sesión puede llegar después del primer render: lo guardado se lee en
  // cada render, y el estado solo recuerda que se ocultó en esta pantalla.
  const [dismissed, setDismissed] = useState(false);
  const hidden = dismissed || readHidden(hiddenKey);

  // Mientras falte un dato no se muestra nada: una lista que aparece y cambia
  // de estado al cargar confunde más de lo que ayuda.
  // Oculta, o si no se pudo saber qué pasos faltan, queda lo que la pantalla
  // tenía antes (el botón para abrir la primera cuenta): nadie se queda sin un
  // camino.
  const failed = session.isError || accounts.isError || history.isError || budgets.isError;
  if (hidden || failed) return fallback;
  if (!hiddenKey || !accounts.isSuccess || !history.isSuccess || !budgets.isSuccess) {
    return null;
  }

  const done: Record<StepId, boolean> = {
    account: accounts.data.length > 0,
    movement: (history.data.pages[0]?.items.length ?? 0) > 0,
    budget: budgets.data.budgets.length > 0,
  };
  const completed = STEPS.filter((step) => done[step]).length;
  const current = STEPS.find((step) => !done[step]);
  if (!current) return null;

  const hide = () => {
    writeHidden(hiddenKey);
    setDismissed(true);
  };

  return (
    <section className={cx(styles.card)} aria-labelledby="first-steps-title">
      <div className={cx(styles.header)}>
        <div className={cx(styles.heading)}>
          <h2 id="first-steps-title" className={cx(styles.title)}>
            {t("firstSteps.title")}
          </h2>
          <p className={cx(styles.subtitle)}>
            {t("firstSteps.subtitle", { completed, total: STEPS.length })}
          </p>
        </div>
        <Button variant="text" onPress={hide}>
          {t("firstSteps.hide")}
        </Button>
      </div>
      <ol className={cx(styles.steps)}>
        {STEPS.map((step, index) => {
          const state = done[step] ? "done" : step === current ? "current" : "pending";
          return (
            <li key={step} className={cx(styles.step)} data-state={state}>
              <span className={cx(styles.marker)} aria-hidden="true">
                {done[step] ? <Icon name="check" size={18} /> : index + 1}
              </span>
              <div className={cx(styles.body)}>
                <p className={cx(styles.stepTitle)}>
                  {t(`firstSteps.steps.${step}.title`)}
                  {done[step] ? (
                    <span className={cx("visually-hidden")}>{t("firstSteps.done")}</span>
                  ) : null}
                </p>
                {done[step] ? null : (
                  <p className={cx(styles.description)}>
                    {t(`firstSteps.steps.${step}.description`)}
                  </p>
                )}
                {state === "current" ? <StepActions step={step} /> : null}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function StepActions({ step }: { step: StepId }) {
  const { t } = useTranslation();
  switch (step) {
    case "account":
      return (
        <div className={cx(styles.actions)}>
          <LinkButton to="/accounts/new" icon="add">
            {t("firstSteps.steps.account.action")}
          </LinkButton>
        </div>
      );
    case "movement":
      return (
        <div className={cx(styles.actions)}>
          <LinkButton to="/transactions/new" icon="add">
            {t("firstSteps.steps.movement.action")}
          </LinkButton>
          <LinkButton to="/transactions/import" variant="text" icon="upload">
            {t("firstSteps.steps.movement.import")}
          </LinkButton>
        </div>
      );
    case "budget":
      return (
        <div className={cx(styles.actions)}>
          <LinkButton to="/budgets/new" icon="add">
            {t("firstSteps.steps.budget.action")}
          </LinkButton>
        </div>
      );
  }
}
