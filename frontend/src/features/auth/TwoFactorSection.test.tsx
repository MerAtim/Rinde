import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "../../App";
import { expectNoA11yViolations } from "../../test/a11y";
import { mockApi } from "../../test/api";
import { jsonResponse, renderWithProviders } from "../../test/render";

const PASSPHRASE = "mi gato come fideos los martes";
const PREFERENCES = {
  "GET /api/preferences": jsonResponse(200, { reference_currency: "ARS", rate_type: "mep" }),
};
// El vector público de la RFC 6238 en Base32: no es un secreto de verdad.
const RFC_6238_BASE32 = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ";
const SETUP = {
  secret: RFC_6238_BASE32,
  provisioning_uri: `otpauth://totp/Rinde:mechi?secret=${RFC_6238_BASE32}&issuer=Rinde&algorithm=SHA1&digits=6&period=30`,
};

function session(twoFactorEnabled: boolean, demo = false) {
  return jsonResponse(200, {
    username: demo ? "demo-k3v9q2m7xa" : "mechi",
    demo_expires_at: demo ? "2026-12-16T20:00:00Z" : null,
    two_factor_enabled: twoFactorEnabled,
  });
}

function bodyOf(init: RequestInit | undefined): unknown {
  return typeof init?.body === "string" ? JSON.parse(init.body) : null;
}

describe("Verificación en dos pasos", () => {
  it("se activa con la contraseña, el QR y un código de la app", async () => {
    let enabled = false;
    let enableBody: unknown = null;
    mockApi({
      ...PREFERENCES,
      "GET /api/auth/me": () => session(enabled),
      "POST /api/auth/me/two-factor/setup": (init) =>
        (bodyOf(init) as { password: string }).password === PASSPHRASE
          ? jsonResponse(200, SETUP)
          : jsonResponse(401, { code: "INVALID_CREDENTIALS" }),
      "POST /api/auth/me/two-factor/enable": (init) => {
        enableBody = bodyOf(init);
        enabled = true;
        return new Response(null, { status: 204 });
      },
    });
    const { container } = renderWithProviders(<App />, { route: "/preferences" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Activar la verificación" }));
    await user.type(screen.getByLabelText("Contraseña"), "otra frase bastante larga");
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("La contraseña no es correcta.")).toBeInTheDocument();

    await user.clear(screen.getByLabelText("Contraseña"));
    await user.type(screen.getByLabelText("Contraseña"), PASSPHRASE);
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    expect(
      await screen.findByRole("img", {
        name: "Código QR para agregar Rinde a tu app de autenticación",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("GEZD GNBV GY3T QOJQ GEZD GNBV GY3T QOJQ")).toBeInTheDocument();
    await expectNoA11yViolations(container);

    await user.type(screen.getByLabelText("Código de verificación"), "287082");
    await user.click(screen.getByRole("button", { name: "Activar" }));

    expect(await screen.findByText("Activa")).toBeInTheDocument();
    expect(screen.getByText(/la verificación en dos pasos quedó activa/)).toBeInTheDocument();
    expect(enableBody).toEqual({ code: "287082" });
    expect(screen.queryByRole("img", { name: /Código QR/ })).not.toBeInTheDocument();
  });

  it("un código equivocado se marca en su campo y no activa nada", async () => {
    mockApi({
      ...PREFERENCES,
      "GET /api/auth/me": session(false),
      "POST /api/auth/me/two-factor/setup": jsonResponse(200, SETUP),
      "POST /api/auth/me/two-factor/enable": jsonResponse(401, {
        code: "TWO_FACTOR_CODE_INVALID",
      }),
    });
    renderWithProviders(<App />, { route: "/preferences" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Activar la verificación" }));
    await user.type(screen.getByLabelText("Contraseña"), PASSPHRASE);
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    await user.click(await screen.findByRole("button", { name: "Activar" }));
    expect(
      await screen.findByText("Ingresá el código de 6 dígitos de tu app."),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText("Código de verificación"), "000000");
    await user.click(screen.getByRole("button", { name: "Activar" }));

    expect(await screen.findByLabelText("Código de verificación")).toHaveAccessibleDescription(
      /El código no es correcto o ya se usó/,
    );
    expect(screen.queryByText("Activa")).not.toBeInTheDocument();
  });

  it("cancelar descarta el QR y vuelve al principio", async () => {
    mockApi({
      ...PREFERENCES,
      "GET /api/auth/me": session(false),
      "POST /api/auth/me/two-factor/setup": jsonResponse(200, SETUP),
    });
    renderWithProviders(<App />, { route: "/preferences" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Activar la verificación" }));
    await user.type(screen.getByLabelText("Contraseña"), PASSPHRASE);
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    await screen.findByRole("img", { name: /Código QR/ });
    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(screen.queryByRole("img", { name: /Código QR/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Activar la verificación" })).toBeInTheDocument();
  });

  it("se desactiva con la contraseña y un código", async () => {
    let enabled = true;
    let disableBody: unknown = null;
    mockApi({
      ...PREFERENCES,
      "GET /api/auth/me": () => session(enabled),
      "POST /api/auth/me/two-factor/disable": (init) => {
        disableBody = bodyOf(init);
        enabled = false;
        return new Response(null, { status: 204 });
      },
    });
    const { container } = renderWithProviders(<App />, { route: "/preferences" });
    const user = userEvent.setup();

    expect(await screen.findByText("Activa")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Desactivar" }));
    await user.type(screen.getByLabelText("Contraseña"), PASSPHRASE);
    await user.click(screen.getByRole("button", { name: "Desactivar" }));
    expect(
      await screen.findByText("Ingresá el código de 6 dígitos de tu app."),
    ).toBeInTheDocument();
    await expectNoA11yViolations(container);

    await user.type(screen.getByLabelText("Código de verificación"), "123456");
    await user.click(screen.getByRole("button", { name: "Desactivar" }));

    expect(
      await screen.findByText("La verificación en dos pasos quedó desactivada."),
    ).toBeInTheDocument();
    expect(disableBody).toEqual({ password: PASSPHRASE, code: "123456" });
    expect(await screen.findByRole("button", { name: "Activar la verificación" })).toBeVisible();
  });

  it("si falta la clave del servidor lo dice arriba del formulario", async () => {
    mockApi({
      ...PREFERENCES,
      "GET /api/auth/me": session(false),
      "POST /api/auth/me/two-factor/setup": jsonResponse(503, { code: "TWO_FACTOR_UNAVAILABLE" }),
    });
    renderWithProviders(<App />, { route: "/preferences" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Activar la verificación" }));
    await user.type(screen.getByLabelText("Contraseña"), PASSPHRASE);
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La verificación en dos pasos no está disponible en este momento.",
    );
  });

  it("en una demo explica que no está disponible", async () => {
    mockApi({ ...PREFERENCES, "GET /api/auth/me": session(false, true) });
    renderWithProviders(<App />, { route: "/preferences" });

    expect(
      await screen.findByText("La demo no tiene verificación en dos pasos."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Activar la verificación" }),
    ).not.toBeInTheDocument();
  });
});
