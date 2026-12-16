import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router";

import { Alert } from "../../shared/ui/Alert";
import { Button } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import { PasswordField } from "../../shared/ui/PasswordField";
import { TextField } from "../../shared/ui/TextField";
import { type AuthErrorCode, login } from "./api";
import styles from "./AuthForm.module.css";
import { AuthLayout } from "./AuthLayout";
import type { AccountDeletedState } from "./DeleteAccountSection";
import { DemoStart } from "./DemoStart";
import { errorCodeOf, fieldOf } from "./errors";
import { TwoFactorCodeField } from "./TwoFactorCodeField";
import { SESSION_QUERY_KEY } from "./useSession";

export function LoginPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const location = useLocation();
  const accountDeleted = (location.state as Partial<AccountDeletedState> | null)?.accountDeleted;
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [twoFactorCode, setTwoFactorCode] = useState("");
  // La cuenta pide el segundo paso (ADR-0038): se muestra el campo del código
  // y el próximo envío lleva los tres datos. No hay sesión a medio abrir.
  const [needsCode, setNeedsCode] = useState(false);
  const [localError, setLocalError] = useState<AuthErrorCode | null>(null);

  const signIn = useMutation({
    mutationFn: () => login(username, password, needsCode ? twoFactorCode : undefined),
    // Al confirmarse la sesión, la ruta de ingreso redirige sola al inicio.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEY }),
    onError: (error) => {
      if (errorCodeOf(error) === "TWO_FACTOR_REQUIRED") {
        setNeedsCode(true);
      }
    },
  });

  const serverCode = errorCodeOf(signIn.error);
  // Que pida el código no es un error: lo dice el aviso de arriba del campo.
  const code = localError ?? (serverCode === "TWO_FACTOR_REQUIRED" ? null : serverCode);
  const field = code ? fieldOf(code) : null;
  const message = code ? t(`auth.errors.${code}`) : "";

  function clearErrors() {
    setLocalError(null);
    signIn.reset();
  }

  return (
    <AuthLayout>
      <section className={cx(styles.card)} aria-labelledby="login-title">
        <div className={cx(styles.heading)}>
          <h1 id="login-title" className={cx(styles.title)}>
            {t("auth.login.title")}
          </h1>
          <p className={cx(styles.subtitle)}>{t("auth.login.subtitle")}</p>
        </div>
        {accountDeleted ? (
          <p role="status" className={cx(styles.notice)}>
            {t("auth.login.accountDeleted")}
          </p>
        ) : null}
        {field === "form" ? <Alert>{message}</Alert> : null}
        {needsCode ? (
          <p role="status" className={cx(styles.notice)}>
            {t("auth.login.twoFactorNotice")}
          </p>
        ) : null}
        <form
          className={cx(styles.form)}
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            let error: AuthErrorCode | null = null;
            if (!username.trim()) {
              error = "USERNAME_REQUIRED";
            } else if (!password) {
              error = "PASSWORD_REQUIRED";
            } else if (needsCode && !twoFactorCode.trim()) {
              error = "TWO_FACTOR_CODE_REQUIRED";
            }
            setLocalError(error);
            if (!error) {
              signIn.mutate();
            }
          }}
        >
          <TextField
            label={t("auth.fields.username")}
            value={username}
            onChange={(value) => {
              setUsername(value);
              // Otra cuenta puede no tener el segundo paso: se vuelve a empezar.
              setNeedsCode(false);
              setTwoFactorCode("");
              clearErrors();
            }}
            autoComplete="username"
            isRequired
            validationBehavior="aria"
            {...(field === "username" ? { errorMessage: message } : {})}
          />
          <PasswordField
            label={t("auth.fields.password")}
            value={password}
            onChange={(value) => {
              setPassword(value);
              clearErrors();
            }}
            autoComplete="current-password"
            isRequired
            validationBehavior="aria"
            {...(field === "password" ? { errorMessage: message } : {})}
          />
          {needsCode ? (
            <TwoFactorCodeField
              label={t("auth.fields.twoFactorCode")}
              description={t("auth.fields.twoFactorCodeHelp")}
              value={twoFactorCode}
              onChange={(value) => {
                setTwoFactorCode(value);
                clearErrors();
              }}
              autoFocus
              {...(field === "twoFactorCode" ? { errorMessage: message } : {})}
            />
          ) : null}
          <div className={cx(styles.submit)}>
            <Button type="submit" isDisabled={signIn.isPending}>
              {signIn.isPending ? t("auth.login.submitting") : t("auth.login.submit")}
            </Button>
          </div>
        </form>
        <div className={cx(styles.heading)}>
          <p className={cx(styles.footer)}>
            {t("auth.login.forgot")}
            <Link to="/recover" className={cx(styles.link)}>
              {t("auth.login.goRecover")}
            </Link>
          </p>
          <p className={cx(styles.footer)}>
            {t("auth.login.noAccount")}
            <Link to="/signup" className={cx(styles.link)}>
              {t("auth.login.goSignup")}
            </Link>
          </p>
        </div>
        <DemoStart />
      </section>
    </AuthLayout>
  );
}
