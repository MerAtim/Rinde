# ADR-0038: Verificación en dos pasos con TOTP y el secreto cifrado con AES-GCM

* **Estado:** Aceptado
* **Fecha:** 2026-12-16

## Contexto

Hasta ahora la contraseña era el único factor. NIST SP 800-63B-4 lo admite con las condiciones que Rinde ya cumple ([ADR-0007](0007-autenticacion.md)), pero era el segundo riesgo aceptado del [modelo de amenazas](../modelo-de-amenazas.md): quien consigue la contraseña, por phishing o porque se reutilizó en otro sitio, entra.

Restricciones:

* Costo cero y sin dominio propio ([ADR-0005](0005-hosting-gratuito.md)). No hay forma confiable de mandar emails ([ADR-0007](0007-autenticacion.md)) y los SMS cuestan.
* La cuenta no guarda datos personales: ni email ni teléfono.
* Tiene que ser opcional. Quien no la active entra como siempre.

## Opciones consideradas

### Opción A: TOTP con una app de autenticación (RFC 6238)

* Pros: estándar abierto, sin costo y sin terceros. Funciona con cualquier app (Google Authenticator, Aegis, 1Password, Bitwarden). No necesita dominio ni datos de la persona.
* Contras: no resiste el phishing: un sitio falso puede pedir el código y usarlo en el momento. El servidor tiene que guardar el secreto de forma recuperable para recalcular cada código.

### Opción B: llaves de acceso (WebAuthn)

* Pros: resisten el phishing, que es lo mejor que hay hoy (NIST SP 800-63B-4 las pone en el nivel más alto).
* Contras: cada llave queda atada al dominio del sitio (el "RP ID"). Rinde todavía no tiene dominio propio: el día que lo tenga, todas las llaves creadas antes dejan de servir. Además suma una biblioteca de verificación de atestaciones y la gestión de varias llaves por cuenta.

### Opción C: código por email o SMS

* Pros: familiar.
* Contras: no hay email ([ADR-0007](0007-autenticacion.md)); el SMS cuesta, pide un dato personal y NIST SP 800-63B-4 lo marca como autenticador restringido por el robo de líneas.

## Decisión

Opción A. Es el segundo factor estándar que se puede ofrecer hoy sin dominio ni costo. Cuando haya dominio propio, las llaves de acceso se pueden sumar como otro factor sin cambiar este.

**1. Parámetros fijos.** HMAC-SHA1, 6 dígitos y pasos de 30 segundos: los únicos que entienden todas las apps (Google Authenticator ignora cualquier otro valor del QR). SHA-1 sigue siendo seguro dentro de un HMAC, porque lo roto es su resistencia a colisiones, que el HMAC no usa (RFC 6238, sección 5.1; NIST SP 800-107). El secreto tiene 160 bits del generador del sistema, el largo que recomienda la RFC 4226. El algoritmo está en el dominio, con la biblioteca estándar, y los tests lo verifican contra los vectores de los apéndices de las dos RFC: son treinta líneas, y una dependencia más no aportaba nada.

**2. Tolerancia de un paso.** Vale el código del paso actual, el anterior y el siguiente: un código recién vencido o un reloj algo corrido. La RFC 6238 (sección 5.2) recomienda uno como máximo.

**3. Cada código sirve una sola vez.** Lo exige NIST SP 800-63B-4. Se guarda el último paso aceptado y solo vale uno posterior. La marca se hace con un `UPDATE` condicional (`WHERE totp_last_step < paso`), así que de dos pedidos simultáneos con el mismo código gana uno solo: PostgreSQL bloquea la fila y el segundo ya ve el paso nuevo.

**4. El secreto se guarda cifrado con AES-256-GCM.** A diferencia de una contraseña, no se puede guardar un hash: para verificar un código hay que recalcularlo con el secreto. Se cifra con una clave que vive solo en la variable de entorno `RINDE_TWO_FACTOR_KEY` (32 bytes en Base64 URL), así que ni la base ni sus respaldos tienen el secreto en claro: quien los robe no puede generar códigos. AES-GCM es cifrado autenticado (NIST SP 800-38D): detecta si el dato se alteró. El identificador de la cuenta va como dato asociado, y un secreto copiado a la fila de otra cuenta no se descifra. El formato lleva un byte de versión, para poder cambiar de clave o de algoritmo más adelante sin adivinar cómo se cifró cada fila. Se usa `cryptography`, la biblioteca de criptografía de referencia en Python, y no una implementación propia.

**5. Sin clave, falla cerrado.** En producción la API no arranca sin `RINDE_TWO_FACTOR_KEY`: sin ella, quien activó la verificación no podría entrar, y es mejor que el error se vea en el despliegue. Fuera de producción es opcional: sin clave, la verificación responde `TWO_FACTOR_UNAVAILABLE` (503) en vez de guardar el secreto en claro o con una clave inventada. La clave se valida al arrancar: 43 caracteres de Base64 URL, sin aceptar caracteres de más.

**6. Activarla lleva dos pedidos.** El primero pide la contraseña (una sesión robada no alcanza para atar la cuenta a otro celular), genera el secreto y lo devuelve para el QR, con `Cache-Control: no-store`. Queda pendiente y no cambia cómo se entra. El segundo lo confirma con un código de la app: así nadie queda afuera por un QR mal escaneado. Al activarla se cierran las demás sesiones, que se abrieron solo con la contraseña.

**7. Ingresar es un solo pedido.** Usuario, contraseña y, si la cuenta lo pide, el código. Sin código, la respuesta es `TWO_FACTOR_REQUIRED` y la pantalla lo pide; con un código equivocado, `TWO_FACTOR_CODE_INVALID`. No queda ninguna sesión a medio abrir esperando el segundo paso, que es una fuente conocida de errores (OWASP Multifactor Authentication Cheat Sheet). Decir que falta el código confirma que la contraseña es correcta: es inherente a cualquier segundo factor, y los topes siguen contando.

**8. Los códigos comparten los topes de la contraseña.** Un código equivocado cuenta como intento fallido para el tope por cuenta (10 en 15 minutos) y para el tope por dirección (30 en 15 minutos). Un código mal escrito (letras, largo equivocado) no cuenta: no prueba nada contra el secreto.

**9. Desactivarla pide la contraseña y un código.** Apagarla es justo lo que querría quien robó la contraseña.

**10. El código de recuperación la apaga.** Es el respaldo del segundo factor: quien lo usa puede haber perdido el celular. Apagarla no le da nada a un atacante que ya tiene el código, porque con él cambia la contraseña y entra igual. Recuperar la cuenta ya cerraba todas las sesiones; ahora además apaga la verificación y lo registra. Se puede volver a activar enseguida.

**11. Una demo no la tiene.** No tiene contraseña con la que confirmar y dura dos horas ([ADR-0028](0028-cuenta-demo.md)). La base lo impide con un `CHECK`.

**12. Restricciones en la base.** Activa, la verificación siempre tiene un último paso usado; apagada, ninguno (`CHECK`). El paso no puede ser negativo.

**13. Registro de seguridad.** `authn_mfa_enabled`, `authn_mfa_disabled` (con `recovery` si la apagó el código de recuperación) y `authn_mfa_fail`, todos WARN ([ADR-0035](0035-registro-de-eventos-de-seguridad.md)). Son nombres propios con la forma del vocabulario de OWASP, que no tiene eventos para un segundo factor.

**14. La exportación no lleva el secreto** ([ADR-0034](0034-borrar-la-cuenta-y-exportar-los-datos.md)): quien robe el archivo podría generar los códigos.

**15. El QR se dibuja en el navegador.** Con `uqr`, que no tiene dependencias, como un SVG oscuro sobre claro también en el tema oscuro (no todos los lectores aceptan un QR invertido). El secreto nunca pasa por un servicio de terceros que genere QR. Al lado va la clave en grupos de cuatro, para quien no pueda escanear.

## Consecuencias

* Positivas: quien tenga solo la contraseña ya no entra a una cuenta con la verificación activa. Ni la base ni los respaldos alcanzan para generar códigos. Todo es estándar y verificable contra las RFC.
* Negativas / costos aceptados:
  * **La clave es un secreto más que custodiar.** Si se pierde o se cambia, quien tenga la verificación activa no puede entrar hasta usar su código de recuperación, que la apaga. Rotar la clave sin ese corte requiere volver a cifrar los secretos: el byte de versión deja lugar para hacerlo, pero el procedimiento todavía no existe.
  * **Restaurar un respaldo exige la misma clave** ([docs/respaldos.md](../respaldos.md)): los respaldos tienen los secretos cifrados, no la clave.
  * **TOTP no resiste el phishing.** Un sitio falso puede pedir el código y usarlo dentro de los 30 segundos. Lo cierran las llaves de acceso, cuando haya dominio propio.
  * **Los topes son por ventana, no por fallas consecutivas.** Quien ya tiene la contraseña puede probar 10 códigos cada 15 minutos: unos 960 por día, con una probabilidad de acertar cerca del 0,3 % diario (3 códigos válidos sobre un millón por intento). NIST SP 800-63B-4 pide no admitir más de 100 fallas consecutivas por cuenta. Cada intento queda en el registro como `authn_mfa_fail`, pero hoy nadie recibe una alerta. Queda como riesgo aceptado en el modelo de amenazas, y lo cierra un tope diario por cuenta.
* Riesgos: que alguien pierda el celular y también el código de recuperación pierde la cuenta, como ya pasaba sin el segundo factor. La pantalla de registro ya exige confirmar que el código se guardó.

## Referencias

* RFC 4226, HOTP: https://www.rfc-editor.org/rfc/rfc4226
* RFC 6238, TOTP: https://www.rfc-editor.org/rfc/rfc6238
* NIST SP 800-63B-4: https://pages.nist.gov/800-63-4/sp800-63b.html
* NIST SP 800-38D, modo GCM: https://csrc.nist.gov/pubs/sp/800/38/d/final
* OWASP Multifactor Authentication Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html
* Formato `otpauth://` de Google Authenticator: https://github.com/google/google-authenticator/wiki/Key-Uri-Format
