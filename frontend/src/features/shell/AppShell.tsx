import { useMutation } from "@tanstack/react-query";
import { Suspense } from "react";
import { useTranslation } from "react-i18next";
import { Outlet, useLocation } from "react-router";

import { AlertNotice } from "../alerts/AlertNotice";
import { AlertsButton } from "../alerts/AlertsButton";
import { logout } from "../auth/api";
import { useSession, useSetSession } from "../auth/useSession";
import { useGenerateDueInstallments } from "../installments/useInstallments";
import { OfflineBanner } from "../pwa/OfflineBanner";
import { useGenerateDueRecurring } from "../recurring/useRecurring";
import { announcementFrom } from "../../shared/navigation/announcement";
import { ThemeToggle } from "../../shared/theme/ThemeToggle";
import { Alert } from "../../shared/ui/Alert";
import { Button } from "../../shared/ui/Button";
import { cx } from "../../shared/ui/cx";
import { IconButton, LinkIconButton } from "../../shared/ui/IconButton";
import { LanguageSelector } from "../../shared/ui/LanguageSelector";
import { type Destination, NavigationRail } from "../../shared/ui/NavigationRail";
import { TopAppBar } from "../../shared/ui/TopAppBar";
import { useMediaQuery } from "../../shared/ui/useMediaQuery";
import styles from "./AppShell.module.css";
import { ContentErrorBoundary } from "./ContentErrorBoundary";
import { DemoBanner } from "./DemoBanner";

/** Marco de las pantallas con sesión: barra superior, navegación principal y contenido. */
export function AppShell() {
  const { t } = useTranslation();
  const location = useLocation();
  const session = useSession();
  const setSession = useSetSession();
  const demoExpiresAt = session.data?.demo_expires_at ?? null;
  useGenerateDueInstallments();
  useGenerateDueRecurring();
  // En un celular el texto no entra junto al idioma y el tema: queda el ícono,
  // con el mismo nombre accesible.
  const isWide = useMediaQuery("(min-width: 600px)");
  const signOut = useMutation({
    mutationFn: logout,
    // Sin sesión, la ruta protegida lleva sola a la pantalla de ingreso.
    onSuccess: () => {
      setSession(null);
    },
  });

  const destinations: Destination[] = [
    { to: "/", label: t("nav.home"), icon: "home", activeIcon: "home-fill", end: true },
    { to: "/accounts", label: t("nav.accounts"), icon: "wallet", activeIcon: "wallet-fill" },
    {
      to: "/transactions",
      label: t("nav.transactions"),
      icon: "movements",
      activeIcon: "movements-fill",
    },
    { to: "/budgets", label: t("nav.budgets"), icon: "savings", activeIcon: "savings-fill" },
  ];

  return (
    <>
      <TopAppBar
        start={<span className={cx(styles.brand)}>{t("app.title")}</span>}
        end={
          <>
            <AlertsButton />
            <LanguageSelector />
            <ThemeToggle />
            <LinkIconButton
              to="/preferences"
              icon="settings"
              label={t("preferences.title")}
              data-tour="settings"
            />
            {isWide ? (
              <Button
                variant="text"
                icon="logout"
                isDisabled={signOut.isPending}
                onPress={() => {
                  signOut.mutate();
                }}
              >
                {t("auth.home.logout")}
              </Button>
            ) : (
              <IconButton
                icon="logout"
                label={t("auth.home.logout")}
                isDisabled={signOut.isPending}
                onPress={() => {
                  signOut.mutate();
                }}
              />
            )}
          </>
        }
      />
      <div className={cx(styles.layout)}>
        <NavigationRail label={t("nav.label")} destinations={destinations} />
        <main className={cx(styles.main)}>
          <OfflineBanner />
          {demoExpiresAt ? <DemoBanner expiresAt={demoExpiresAt} /> : null}
          {signOut.isError ? <Alert>{t("auth.errors.NETWORK_ERROR")}</Alert> : null}
          <p role="status" className={cx(styles.announcement)}>
            {announcementFrom(location.state)}
          </p>
          <ContentErrorBoundary key={location.pathname}>
            <Suspense
              fallback={
                <p role="status" className={cx(styles.loading)}>
                  {t("nav.loading")}
                </p>
              }
            >
              <Outlet />
            </Suspense>
          </ContentErrorBoundary>
          <AlertNotice />
        </main>
      </div>
    </>
  );
}
