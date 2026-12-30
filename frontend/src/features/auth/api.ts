import { ApiRequestError, createApiClient, type TransportErrorCode } from "../../shared/api/http";
import type { components } from "../../shared/api/schema";

export type Session = components["schemas"]["MeResponse"];
export type RegisterResponse = components["schemas"]["RegisterResponse"];
export type RecoverResponse = components["schemas"]["RecoverResponse"];
export type DemoResponse = components["schemas"]["DemoResponse"];
export type TwoFactorSetup = components["schemas"]["TwoFactorSetupResponse"];

/** Códigos estables que devuelve la API (ADR-0007). */
const SERVER_CODES = [
  "USERNAME_INVALID",
  "USERNAME_RESERVED",
  "USERNAME_TAKEN",
  "PASSWORD_TOO_SHORT",
  "PASSWORD_TOO_LONG",
  "PASSWORD_CONTAINS_USERNAME",
  "PASSWORD_TOO_SIMPLE",
  "PASSWORD_COMPROMISED",
  "INVALID_CREDENTIALS",
  "RECOVERY_CODE_INVALID",
  "TOO_MANY_ATTEMPTS",
  "DEMO_UNAVAILABLE",
  "DEMO_NOT_DELETABLE",
  "TWO_FACTOR_REQUIRED",
  "TWO_FACTOR_CODE_INVALID",
  "TWO_FACTOR_LOCKED",
  "TWO_FACTOR_ALREADY_ENABLED",
  "TWO_FACTOR_NOT_ENABLED",
  "TWO_FACTOR_SETUP_MISSING",
  "TWO_FACTOR_NOT_FOR_DEMO",
  "TWO_FACTOR_UNAVAILABLE",
  "NOT_AUTHENTICATED",
  "CSRF_REJECTED",
] as const;

/** Los del servidor, más los que detecta el propio formulario o la red. */
export type AuthErrorCode =
  | (typeof SERVER_CODES)[number]
  | "USERNAME_REQUIRED"
  | "PASSWORD_REQUIRED"
  | "RECOVERY_CODE_REQUIRED"
  | "TWO_FACTOR_CODE_REQUIRED"
  | TransportErrorCode;

const api = createApiClient(SERVER_CODES);

export const isAuthApiError = api.isError;

/** La sesión actual, o null si no hay ninguna abierta. */
export async function fetchSession(signal: AbortSignal): Promise<Session | null> {
  try {
    const response = await api.get("/api/auth/me", signal);
    return (await response.json()) as Session;
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 401) {
      return null;
    }
    throw error;
  }
}

export async function register(username: string, password: string): Promise<RegisterResponse> {
  const response = await api.post("/api/auth/register", { username, password });
  return (await response.json()) as RegisterResponse;
}

/**
 * Con la verificación en dos pasos activa, sin código responde
 * TWO_FACTOR_REQUIRED y se vuelve a mandar todo con el código (ADR-0038).
 */
export async function login(
  username: string,
  password: string,
  twoFactorCode?: string,
): Promise<void> {
  await api.post(
    "/api/auth/login",
    twoFactorCode ? { username, password, two_factor_code: twoFactorCode } : { username, password },
  );
}

/** Una cuenta demo propia, con datos de ejemplo, que se borra sola (ADR-0028). */
export async function startDemo(): Promise<DemoResponse> {
  const response = await api.post("/api/auth/demo");
  return (await response.json()) as DemoResponse;
}

export async function logout(): Promise<void> {
  await api.post("/api/auth/logout");
}

/** Borra la cuenta y todos sus datos en el momento; se confirma con la contraseña (ADR-0034). */
export async function deleteAccount(password: string): Promise<void> {
  await api.post("/api/auth/me/delete", { password });
}

/** Genera el secreto para el QR; no cambia cómo se entra hasta confirmarlo con un código. */
export async function setupTwoFactor(password: string): Promise<TwoFactorSetup> {
  const response = await api.post("/api/auth/me/two-factor/setup", { password });
  return (await response.json()) as TwoFactorSetup;
}

export async function enableTwoFactor(code: string): Promise<void> {
  await api.post("/api/auth/me/two-factor/enable", { code });
}

export async function disableTwoFactor(password: string, code: string): Promise<void> {
  await api.post("/api/auth/me/two-factor/disable", { password, code });
}

export async function recover(
  username: string,
  recoveryCode: string,
  newPassword: string,
): Promise<RecoverResponse> {
  const response = await api.post("/api/auth/recover", {
    username,
    recovery_code: recoveryCode,
    new_password: newPassword,
  });
  return (await response.json()) as RecoverResponse;
}
