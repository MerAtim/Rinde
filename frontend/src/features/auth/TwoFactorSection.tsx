import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Alert } from "../../shared/ui/Alert";
import { Button } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import { PasswordField } from "../../shared/ui/PasswordField";
import { QrCode } from "../../shared/ui/QrCode";
import { StatusChip } from "../../shared/ui/StatusChip";
import {
  type AuthErrorCode,
  disableTwoFactor,
  enableTwoFactor,
  setupTwoFactor,
  type TwoFactorSetup,
} from "./api";
import { errorCodeOf } from "./errors";
import { TwoFactorCodeField } from "./TwoFactorCodeField";
import styles from "./TwoFactorSection.module.css";
import { SESSION_QUERY_KEY, useSession } from "./useSession";

type Step = "idle" | "password" | "scan" | "disable";

// Los errores de estos campos van junto al campo; el resto, arriba del formulario.
const PASSWORD_ERRORS = ["PASSWORD_REQUIRED", "INVALID_CREDENTIALS"] as const;
const CODE_ERRORS = ["TWO_FACTOR_CODE_REQUIRED", "TWO_FACTOR_CODE_INVALID"] as const;

function oneOf<T extends AuthErrorCode>(
  code: AuthErrorCode | null,
  options: readonly T[],
): T | null {
  return options.find((option) => option === code) ?? null;
}

/** La clave en grupos de 4, como la muestran las apps, para copiarla sin perderse. */
function grouped(secret: string): string {
  return secret.replace(/(.{4})(?=.)/g, "$1 ");
}

/**
 * Verificación en dos pasos con una app de autenticación (ADR-0038).
 *
 * Todo pasa en la misma sección, sin diálogos: ninguno de los pasos es
 * irreversible (docs/design-system.md). Activarla pide la contraseña, muestra
 * el QR y se confirma con un código de la app; recién ahí cambia cómo se entra.
 */
export function TwoFactorSection() {
  const { t } = useTranslation();
  const session = useSession();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<Step>("idle");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<TwoFactorSetup | null>(null);
  const [localError, setLocalError] = useState<AuthErrorCode | null>(null);
  const [notice, setNotice] = useState<"enabled" | "disabled" | null>(null);

  const start = useMutation({
    mutationFn: () => setupTwoFactor(password),
    onSuccess: (result) => {
      setSetup(result);
      setPassword("");
      setStep("scan");
    },
  });
  const enable = useMutation({
    mutationFn: () => enableTwoFactor(code),
    onSuccess: () => {
      finish("enabled");
    },
  });
  const disable = useMutation({
    mutationFn: () => disableTwoFactor(password, code),
    onSuccess: () => {
      finish("disabled");
    },
  });

  function finish(result: "enabled" | "disabled") {
    reset();
    setNotice(result);
    void queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEY });
  }

  function reset() {
    setStep("idle");
    setPassword("");
    setCode("");
    setSetup(null);
    setLocalError(null);
    start.reset();
    enable.reset();
    disable.reset();
  }

  function clearErrors() {
    setLocalError(null);
    start.reset();
    enable.reset();
    disable.reset();
  }

  const isDemo = Boolean(session.data?.demo_expires_at);
  const isEnabled = Boolean(session.data?.two_factor_enabled);
  const error = localError ?? errorCodeOf(start.error ?? enable.error ?? disable.error);
  const passwordError = oneOf(error, PASSWORD_ERRORS);
  const codeError = oneOf(error, CODE_ERRORS);
  const formError = error && !passwordError && !codeError ? error : null;

  return (
    <section className={cx(styles.section)} aria-labelledby="two-factor-title">
      <div className={cx(styles.heading)}>
        <h2 id="two-factor-title" className={cx(styles.title)}>
          {t("account.twoFactor.title")}
        </h2>
        {isEnabled ? (
          <StatusChip tone="ok" icon="check-circle" label={t("account.twoFactor.statusOn")} />
        ) : null}
      </div>
      <p role="status" className={cx(styles.notice)}>
        {notice ? t(`account.twoFactor.${notice}`) : ""}
      </p>
      {isDemo ? <p className={cx(styles.text)}>{t("account.twoFactor.demo")}</p> : null}
      {!isDemo && step === "idle" ? (
        <>
          <p className={cx(styles.text)}>
            {t(isEnabled ? "account.twoFactor.descriptionOn" : "account.twoFactor.descriptionOff")}
          </p>
          <div>
            <Button
              variant="outlined"
              onPress={() => {
                setNotice(null);
                setStep(isEnabled ? "disable" : "password");
              }}
            >
              {t(isEnabled ? "account.twoFactor.disable" : "account.twoFactor.start")}
            </Button>
          </div>
        </>
      ) : null}

      {step === "password" ? (
        <form
          className={cx(styles.form)}
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (!password) {
              setLocalError("PASSWORD_REQUIRED");
              return;
            }
            start.mutate();
          }}
        >
          <p className={cx(styles.text)}>{t("account.twoFactor.confirmPassword")}</p>
          {formError ? <Alert>{t(`auth.errors.${formError}`)}</Alert> : null}
          <PasswordField
            label={t("account.twoFactor.password")}
            autoComplete="current-password"
            value={password}
            onChange={(value) => {
              setPassword(value);
              clearErrors();
            }}
            isDisabled={start.isPending}
            {...(passwordError
              ? { errorMessage: t(`account.twoFactor.errors.${passwordError}`) }
              : {})}
          />
          <div className={cx(styles.actions)}>
            <Button type="submit" isDisabled={start.isPending}>
              {start.isPending
                ? t("account.twoFactor.continuing")
                : t("account.twoFactor.continue")}
            </Button>
            <Button variant="text" onPress={reset} isDisabled={start.isPending}>
              {t("account.twoFactor.cancel")}
            </Button>
          </div>
        </form>
      ) : null}

      {step === "scan" && setup ? (
        <form
          className={cx(styles.form)}
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (!code.trim()) {
              setLocalError("TWO_FACTOR_CODE_REQUIRED");
              return;
            }
            enable.mutate();
          }}
        >
          {formError ? <Alert>{t(`auth.errors.${formError}`)}</Alert> : null}
          <ol className={cx(styles.steps)}>
            <li className={cx(styles.step)}>
              <div className={cx(styles.stepBody)}>
                <p className={cx(styles.text)}>{t("account.twoFactor.scan")}</p>
                <QrCode value={setup.provisioning_uri} label={t("account.twoFactor.qrLabel")} />
                <p className={cx(styles.text)}>{t("account.twoFactor.manual")}</p>
                <code className={cx(styles.secret)}>{grouped(setup.secret)}</code>
              </div>
            </li>
            <li className={cx(styles.step)}>
              <div className={cx(styles.stepBody)}>
                <p className={cx(styles.text)}>{t("account.twoFactor.enterCode")}</p>
                <TwoFactorCodeField
                  label={t("account.twoFactor.code")}
                  value={code}
                  onChange={(value) => {
                    setCode(value);
                    clearErrors();
                  }}
                  isDisabled={enable.isPending}
                  {...(codeError
                    ? { errorMessage: t(`account.twoFactor.errors.${codeError}`) }
                    : {})}
                />
              </div>
            </li>
          </ol>
          <div className={cx(styles.actions)}>
            <Button type="submit" isDisabled={enable.isPending}>
              {enable.isPending ? t("account.twoFactor.enabling") : t("account.twoFactor.enable")}
            </Button>
            <Button variant="text" onPress={reset} isDisabled={enable.isPending}>
              {t("account.twoFactor.cancel")}
            </Button>
          </div>
        </form>
      ) : null}

      {step === "disable" ? (
        <form
          className={cx(styles.form)}
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (!password) {
              setLocalError("PASSWORD_REQUIRED");
              return;
            }
            if (!code.trim()) {
              setLocalError("TWO_FACTOR_CODE_REQUIRED");
              return;
            }
            disable.mutate();
          }}
        >
          <p className={cx(styles.text)}>{t("account.twoFactor.disableIntro")}</p>
          {formError ? <Alert>{t(`auth.errors.${formError}`)}</Alert> : null}
          <PasswordField
            label={t("account.twoFactor.password")}
            autoComplete="current-password"
            value={password}
            onChange={(value) => {
              setPassword(value);
              clearErrors();
            }}
            isDisabled={disable.isPending}
            {...(passwordError
              ? { errorMessage: t(`account.twoFactor.errors.${passwordError}`) }
              : {})}
          />
          <TwoFactorCodeField
            label={t("account.twoFactor.code")}
            value={code}
            onChange={(value) => {
              setCode(value);
              clearErrors();
            }}
            isDisabled={disable.isPending}
            {...(codeError ? { errorMessage: t(`account.twoFactor.errors.${codeError}`) } : {})}
          />
          <div className={cx(styles.actions)}>
            <Button type="submit" isDisabled={disable.isPending}>
              {disable.isPending
                ? t("account.twoFactor.disabling")
                : t("account.twoFactor.disable")}
            </Button>
            <Button variant="text" onPress={reset} isDisabled={disable.isPending}>
              {t("account.twoFactor.cancel")}
            </Button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
