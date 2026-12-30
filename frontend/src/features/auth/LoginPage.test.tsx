import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "../../App";
import { expectNoA11yViolations } from "../../test/a11y";
import { mockApi } from "../../test/api";
import { jsonResponse, renderWithProviders } from "../../test/render";

const PASSPHRASE = "mi gato come fideos los martes";

async function signIn(password: string) {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Nombre de usuario"), "mechi");
  await user.type(screen.getByLabelText("Contraseña"), password);
  await user.click(screen.getByRole("button", { name: "Ingresar" }));
}

describe("Ingresar", () => {
  it("avisa que los datos no son correctos sin decir cuál", async () => {
    mockApi({
      "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": jsonResponse(401, { code: "INVALID_CREDENTIALS" }),
    });
    renderWithProviders(<App />, { route: "/login" });

    await signIn("otra frase bastante larga");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El usuario o la contraseña no son correctos.",
    );
  });

  it("con datos correctos abre la sesión y lleva al inicio", async () => {
    let signedIn = false;
    mockApi({
      "GET /api/auth/me": () =>
        signedIn
          ? jsonResponse(200, { username: "mechi" })
          : jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": () => {
        signedIn = true;
        return new Response(null, { status: 204 });
      },
    });
    renderWithProviders(<App />, { route: "/login" });

    await signIn(PASSPHRASE);

    expect(await screen.findByRole("heading", { level: 1, name: "Resumen" })).toBeInTheDocument();
  });

  it("con la verificación en dos pasos pide el código y lo manda junto con la contraseña", async () => {
    let signedIn = false;
    const bodies: unknown[] = [];
    mockApi({
      "GET /api/auth/me": () =>
        signedIn
          ? jsonResponse(200, {
              username: "mechi",
              demo_expires_at: null,
              two_factor_enabled: true,
            })
          : jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": (init) => {
        const body = typeof init?.body === "string" ? (JSON.parse(init.body) as object) : {};
        bodies.push(body);
        if (!("two_factor_code" in body)) {
          return jsonResponse(401, { code: "TWO_FACTOR_REQUIRED" });
        }
        signedIn = true;
        return new Response(null, { status: 204 });
      },
    });
    renderWithProviders(<App />, { route: "/login" });
    const user = userEvent.setup();

    await signIn(PASSPHRASE);

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Tu cuenta tiene la verificación en dos pasos.",
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    const field = screen.getByLabelText("Código de verificación");
    expect(field).toHaveFocus();
    expect(field).toHaveAttribute("autocomplete", "one-time-code");
    expect(field).toHaveAttribute("inputmode", "numeric");

    await user.click(screen.getByRole("button", { name: "Ingresar" }));
    expect(
      await screen.findByText("Ingresá el código de 6 dígitos de tu app."),
    ).toBeInTheDocument();
    expect(bodies).toHaveLength(1);

    await user.type(field, "123 456");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Resumen" })).toBeInTheDocument();
    expect(bodies[1]).toEqual({
      username: "mechi",
      password: PASSPHRASE,
      two_factor_code: "123 456",
    });
  });

  it("un código equivocado se marca en su campo", async () => {
    mockApi({
      "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": (init) =>
        typeof init?.body === "string" && init.body.includes("two_factor_code")
          ? jsonResponse(401, { code: "TWO_FACTOR_CODE_INVALID" })
          : jsonResponse(401, { code: "TWO_FACTOR_REQUIRED" }),
    });
    renderWithProviders(<App />, { route: "/login" });
    const user = userEvent.setup();

    await signIn(PASSPHRASE);
    await user.type(await screen.findByLabelText("Código de verificación"), "000000");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));

    expect(await screen.findByLabelText("Código de verificación")).toHaveAccessibleDescription(
      /El código no es correcto o ya se usó/,
    );
  });

  it("con el tope diario de códigos, explica la salida y deja recuperar la cuenta", async () => {
    mockApi({
      "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": (init) =>
        typeof init?.body === "string" && init.body.includes("two_factor_code")
          ? jsonResponse(429, { code: "TWO_FACTOR_LOCKED" })
          : jsonResponse(401, { code: "TWO_FACTOR_REQUIRED" }),
    });
    const { container } = renderWithProviders(<App />, { route: "/login" });
    const user = userEvent.setup();

    await signIn(PASSPHRASE);
    await user.type(await screen.findByLabelText("Código de verificación"), "000000");
    await user.click(screen.getByRole("button", { name: "Ingresar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /demasiados códigos equivocados en las últimas 24 horas/,
    );
    expect(container.querySelector('a[href="/recover"]')).toBeInTheDocument();
    await expectNoA11yViolations(container);
  });

  it("si cambia el usuario, deja de pedir el código", async () => {
    mockApi({
      "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }),
      "POST /api/auth/login": jsonResponse(401, { code: "TWO_FACTOR_REQUIRED" }),
    });
    renderWithProviders(<App />, { route: "/login" });
    const user = userEvent.setup();

    await signIn(PASSPHRASE);
    await screen.findByLabelText("Código de verificación");
    await user.type(screen.getByLabelText("Nombre de usuario"), "x");

    expect(screen.queryByLabelText("Código de verificación")).not.toBeInTheDocument();
  });

  it("permite ver la contraseña para revisar lo escrito", async () => {
    mockApi({ "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }) });
    renderWithProviders(<App />, { route: "/login" });
    const user = userEvent.setup();

    const password = await screen.findByLabelText("Contraseña");
    expect(password).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "Mostrar la contraseña" }));

    expect(password).toHaveAttribute("type", "text");
  });

  it("no tiene problemas de accesibilidad", async () => {
    mockApi({ "GET /api/auth/me": jsonResponse(401, { code: "NOT_AUTHENTICATED" }) });
    const { container } = renderWithProviders(<App />, { route: "/login" });

    await screen.findByRole("heading", { name: "Ingresá a Rinde" });

    await expectNoA11yViolations(container);
  });
});
