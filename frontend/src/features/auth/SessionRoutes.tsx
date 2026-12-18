import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Navigate, Outlet } from "react-router";

import { useOnline } from "../../shared/pwa/useOnline";
import { SessionScreen } from "./SessionScreen";
import { SESSION_QUERY_KEY, useSession } from "./useSession";

/**
 * La sesión, y si no llega porque no hay red (ADR-0039). Sin red, la espera no
 * es el servidor que despierta: se dice que no hay conexión. Al volver la red
 * se pide de nuevo enseguida, sin esperar el próximo reintento (hasta 10
 * segundos) ni quedarse en el error si los reintentos ya se agotaron.
 *
 * Se cancela antes de pedir porque, sin datos, refetch no corta la espera
 * entre reintentos: se sumaría a ella.
 */
function useSessionGate() {
  const session = useSession();
  const online = useOnline();
  const queryClient = useQueryClient();
  const { refetch, isSuccess } = session;
  const wasOnline = useRef(online);

  useEffect(() => {
    if (online && !wasOnline.current && !isSuccess) {
      void queryClient.cancelQueries({ queryKey: SESSION_QUERY_KEY }).then(() => refetch());
    }
    wasOnline.current = online;
  }, [online, isSuccess, queryClient, refetch]);

  return { session, offline: !online || session.isPaused };
}

/** Pantallas que requieren sesión: sin ella, se va a ingresar. */
export function RequireSession() {
  const { session, offline } = useSessionGate();

  if (session.isPending) {
    return <SessionScreen state={offline ? "offline" : "loading"} />;
  }
  if (session.isError) {
    return offline ? (
      <SessionScreen state="offline" />
    ) : (
      <SessionScreen
        state="error"
        onRetry={() => {
          void session.refetch();
        }}
      />
    );
  }
  if (session.data === null) {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
}

/**
 * Pantallas de ingreso: con sesión abierta no tienen sentido, se va al inicio.
 * Salvo en una demo, que no es la cuenta de nadie: desde ella se puede crear la
 * propia o ingresar, y la sesión nueva reemplaza a la de la demo (ADR-0028).
 */
export function RedirectIfSession() {
  const { session, offline } = useSessionGate();

  if (session.isPending) {
    return <SessionScreen state={offline ? "offline" : "loading"} />;
  }
  const isDemo = Boolean(session.data?.demo_expires_at);
  if (session.data && !isDemo) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}
