import { useSyncExternalStore } from "react";

/**
 * El pedido de instalación del navegador (Chrome, Edge, Samsung Internet).
 * No está en los tipos del DOM porque no es un estándar: Safari y Firefox no
 * lo tienen, y ahí se instala desde el menú del navegador.
 */
interface BeforeInstallPromptEvent extends Event {
  prompt(): Promise<void>;
  readonly userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

/**
 * * `installed`: ya se abre como app (o se acaba de instalar).
 * * `available`: el navegador ofrece instalarla con un botón propio.
 * * `manual`: hay que hacerlo desde el menú del navegador.
 */
export type InstallState = "installed" | "available" | "manual";

let deferred: BeforeInstallPromptEvent | null = null;
let installed = false;
const listeners = new Set<() => void>();

function notify(): void {
  for (const listener of listeners) {
    listener();
  }
}

function isStandalone(target: Window): boolean {
  const iosStandalone = (target.navigator as { standalone?: boolean }).standalone === true;
  const displayStandalone =
    typeof target.matchMedia === "function" &&
    target.matchMedia("(display-mode: standalone)").matches;
  return iosStandalone || displayStandalone;
}

/**
 * El navegador avisa una sola vez, al cargar la página, que se puede instalar.
 * Hay que escucharlo desde el arranque y guardarlo para cuando la persona
 * llegue a Configuración.
 */
export function listenForInstall(target: Window = window): () => void {
  installed = isStandalone(target);
  const onPrompt = (event: Event) => {
    event.preventDefault();
    deferred = event as BeforeInstallPromptEvent;
    notify();
  };
  const onInstalled = () => {
    deferred = null;
    installed = true;
    notify();
  };
  target.addEventListener("beforeinstallprompt", onPrompt);
  target.addEventListener("appinstalled", onInstalled);
  return () => {
    target.removeEventListener("beforeinstallprompt", onPrompt);
    target.removeEventListener("appinstalled", onInstalled);
    deferred = null;
    installed = false;
  };
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function snapshot(): InstallState {
  if (installed) {
    return "installed";
  }
  return deferred ? "available" : "manual";
}

export function useInstallState(): InstallState {
  return useSyncExternalStore(subscribe, snapshot, () => "manual");
}

/**
 * Abre el diálogo de instalación del navegador. El pedido se puede usar una
 * sola vez: si la persona lo rechaza, queda la instalación desde el menú.
 */
export async function promptInstall(): Promise<void> {
  const event = deferred;
  if (!event) {
    return;
  }
  deferred = null;
  notify();
  await event.prompt();
  const { outcome } = await event.userChoice;
  if (outcome === "accepted") {
    installed = true;
    notify();
  }
}
