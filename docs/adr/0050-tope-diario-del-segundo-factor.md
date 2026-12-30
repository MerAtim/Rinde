# ADR-0050: Tope diario de códigos equivocados del segundo factor

* **Estado:** Aceptado
* **Fecha:** 2026-12-29

## Contexto

[ADR-0038](0038-verificacion-en-dos-pasos.md) dejó un riesgo aceptado: los códigos comparten el tope de la contraseña, 10 fallas cada 15 minutos. Quien ya tiene la contraseña y va despacio puede probar unos 960 códigos por día. Con 3 códigos válidos sobre un millón por intento, es cerca de un 0,3 % diario de acertar, y sostenido un año, más de la mitad de las veces entra.

Restricciones:

* No hay email ni teléfono ([ADR-0007](0007-autenticacion.md)): no se le puede avisar a la persona ni mandarle un desbloqueo.
* Un bloqueo es también un arma: quien tiene la contraseña puede provocarlo a propósito.
* Render no tiene programador de tareas en el plan gratuito: la limpieza va donde hay escritura.

## Opciones consideradas

### Opción A: tope de fallas en una ventana de 24 horas

* Pros: se levanta solo, así que un bloqueo provocado no deja a nadie afuera para siempre. Es la misma forma que los topes que ya existen.
* Contras: no pone un máximo total. En varios días se pasan las 100 fallas consecutivas que NIST SP 800-63B-4 pone como límite.

### Opción B: contador de fallas consecutivas que bloquea el factor hasta recuperar la cuenta

* Pros: es la letra de NIST SP 800-63B-4.
* Contras: quien tiene la contraseña puede bloquear al titular de forma permanente, y si esa persona perdió además el código de recuperación, pierde la cuenta. Sin email no hay otra salida que ofrecerle.

### Opción C: espera creciente entre intentos

* Pros: molesta poco a quien se equivoca una o dos veces.
* Contras: más estado y más casos que probar para llegar a un número diario parecido.

## Decisión

Opción A, con 20 códigos equivocados en 24 horas por cuenta.

**1. Por qué 20.** Es el doble del tope de 15 minutos: una persona puede bloquearse una vez, esperar y volver a equivocarse sin tocar el del día. Para quien adivina, baja la probabilidad de un 0,3 % a un 0,006 % diario, unas 48 veces menos.

**2. Se revisa después de la contraseña y antes del código.** Con la cuenta en el tope no se prueba ningún código, ni el correcto: si el correcto entrara, el tope no frenaría nada. Vale para ingresar y para desactivar la verificación.

**3. Ingresar bien no reinicia la cuenta.** El tope de 15 minutos sí se reinicia. Acá, cada ingreso del titular le daría 20 intentos nuevos a quien está probando.

**4. La salida es el código de recuperación.** Apaga la verificación, cambia la contraseña y borra las fallas, que eran contra un secreto que ya no existe. Es además lo que corresponde hacer: si alguien llegó al tope, tiene la contraseña. Desactivar la verificación también las borra.

**5. Un candado por cuenta.** Antes de contar se bloquea la fila de la cuenta (`SELECT ... FOR NO KEY UPDATE`) hasta registrar la falla. Sin él, muchos pedidos simultáneos leerían la misma cuenta y pasarían todos. Un test contra PostgreSQL lo verifica.

**6. Una tabla aparte.** `two_factor_failures` guarda solo la cuenta y la hora. No se reutiliza `failed_login_attempts` porque esa se purga a los 15 minutos y se borra al ingresar bien. Las filas se purgan a las 24 horas y se van en cascada con la cuenta. No salen en la exportación, como los demás registros de seguridad.

**7. Los códigos de la activación no cuentan.** Quien está activando la verificación acaba de recibir el secreto: no hay nada que adivinar. Siguen contando para el tope de 15 minutos. Un código mal escrito tampoco cuenta, como en ADR-0038.

**8. Un error propio.** `TWO_FACTOR_LOCKED` (429, con `Retry-After`), distinto de `TOO_MANY_ATTEMPTS`, porque la espera y la salida son otras. Solo lo ve quien ya puso bien la contraseña, igual que `TWO_FACTOR_REQUIRED`: no revela nada nuevo.

**9. Un evento propio que alerta con uno solo.** `authn_mfa_lock` se registra en cada pedido frenado, y la alerta horaria ([ADR-0040](0040-alertas-de-seguridad.md)) avisa desde el primero. El umbral de `authn_mfa_fail`, 10 por hora, no ve a quien va despacio; este sí.

## Consecuencias

* Positivas: adivinar el código deja de rendir, y un intento sostenido queda a la vista.
* Negativas / costos aceptados:
  * **Quien tiene la contraseña puede dejar al titular sin su segundo factor por hasta 24 horas,** y repetirlo. El titular entra con el código de recuperación, y al cambiar la contraseña lo corta. Las sesiones ya abiertas siguen andando.
  * **`Retry-After` dice siempre 24 horas,** aunque el tope puede levantarse antes, cuando la falla más vieja sale de la ventana. Es el mismo criterio que los otros topes: prometer de más sería peor.
  * **No cumple la letra de NIST SP 800-63B-4** sobre 100 fallas consecutivas: a 20 por día se pasan en cinco días. Se acepta porque la opción B permite un bloqueo permanente en un servicio sin otro canal para recuperar la cuenta. Sostenido un año, el riesgo de acertar es de cerca del 2 %, con una alerta cada día.
* Riesgos: que la alerta no se atienda. Queda en el [modelo de amenazas](../modelo-de-amenazas.md). Lo cierran las llaves de acceso, cuando haya dominio propio.

## Referencias

* NIST SP 800-63B-4, límite de intentos: https://pages.nist.gov/800-63-4/sp800-63b.html
* OWASP Multifactor Authentication Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html
* PostgreSQL, bloqueo de filas: https://www.postgresql.org/docs/18/explicit-locking.html
