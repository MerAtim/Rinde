import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import { createQueryClient } from "./queryClient";
import { installStaleChunkReload } from "./shared/navigation/staleChunks";
import { listenForInstall } from "./shared/pwa/install";
import { registerServiceWorker } from "./shared/pwa/registerServiceWorker";
// Tipografías autoalojadas (ADR-0006): la CSP no permite fuentes de terceros.
import "@fontsource-variable/lexend/wght.css";
import "@fontsource-variable/google-sans-flex/opsz.css";
import "./shared/design/tokens.css";
import "./shared/design/base.css";
import "./i18n";

const container = document.getElementById("root");
if (!container) {
  throw new Error("No se encontró el elemento #root");
}

installStaleChunkReload();
listenForInstall();
// Solo en el build: en desarrollo, un service worker serviría código viejo
// mientras se edita (ADR-0039).
if (import.meta.env.PROD) {
  registerServiceWorker();
}
const queryClient = createQueryClient();

createRoot(container).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
