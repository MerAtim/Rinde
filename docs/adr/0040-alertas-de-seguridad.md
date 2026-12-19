# ADR-0040: Alertas de seguridad con un workflow que lee el registro de Render y avisa en un issue

* **Estado:** Aceptado
* **Fecha:** 2026-12-18

## Contexto

[ADR-0035](0035-registro-de-eventos-de-seguridad.md) dejó un registro de seguridad en la salida estándar, con el vocabulario de OWASP, y aceptó un hueco: no hay alertas, alguien tiene que mirar el registro. Es la mitad "monitoreo" del puesto A09 de OWASP Top 10 2021. ASVS 5.0 (V16) pide además que los eventos de seguridad se puedan detectar a tiempo, no solo reconstruir después.

Restricciones:

* Sin presupuesto: la solución tiene que ser gratuita.
* El repositorio es público. Todo lo que se publique en él (issues, registros de Actions, artefactos) lo puede leer cualquiera.
* Las direcciones IP son datos personales (Ley 25.326) y ADR-0035 las guarda solo en Render, durante su retención.
* La persona a cargo ya recibe avisos de GitHub por mail y en la app: el respaldo diario y la auditoría de dependencias abren issues cuando fallan.

Hechos verificados el 2026-12-18:

* Render tiene una API para leer los logs: `GET /v1/logs`, con filtro por recurso, ventana de tiempo y texto, hasta 100 líneas por página y paginación por tiempo (`hasMore`, `nextStartTime`, `nextEndTime`). La documentación no dice que esté excluida del plan Hobby.
* Render guarda los logs 7 días en el plan Hobby.
* Las claves de la API de Render pueden ser de un solo espacio de trabajo y de solo lectura ("scoped API keys"). La documentación no menciona que venzan; se revocan al instante.
* Render puede reenviar los logs a un tercero por syslog o HTTPS ("log streams").

## Opciones consideradas

### Opción A: reenviar el registro a un recolector externo con alertas (Better Stack, Grafana Cloud)

* Pros: alertas en minutos, búsqueda y retención más larga.
* Contras: otro tercero que recibe todas las líneas, con las direcciones IP. Hay que revisar los límites de su plan gratuito y aceptar sus condiciones de tratamiento de datos. Suma una cuenta y un panel más que mantener.

### Opción B: que la API cuente los eventos y mande el aviso

* Pros: el aviso sale en el momento.
* Contras: la API se duerme, se reinicia y corre en una sola instancia: un contador en memoria se pierde. Guardarlo en la base es lo que ADR-0035 descartó. Además, quien compromete la API también puede apagar su propia alarma.

### Opción C: un workflow programado que lee el registro con la API de Render y avisa en un issue

* Pros: no suma terceros: Render y GitHub ya están. El vigilante corre fuera de la API, así que comprometerla no lo apaga. El aviso llega por el mismo canal que el respaldo y la auditoría.
* Contras: hasta una hora de demora. La clave de Render queda en GitHub. El issue es público, así que solo puede llevar conteos. GitHub puede demorar o saltear una corrida programada.

### Opción D: mandar el aviso por Telegram desde el mismo workflow

* Pros: mensaje privado e inmediato en el celular.
* Contras: otro tercero y otro secreto (el token del bot), para ganar unos minutos sobre el mail de GitHub.

## Decisión

Opción C, elegida con la persona a cargo.

* **Qué corre:** `python -m rinde.monitoring`, un módulo del backend que no forma parte de la API ni importa su código. Lee el formato del registro, no el código que lo escribe. Un contrato de import-linter lo garantiza y un test verifica que cada evento vigilado exista en el catálogo de la API.
* **Cuándo:** cada hora, en el minuto 17. Revisa, hora por hora, todas las horas completas desde la última corrida que leyó bien, hasta 48 horas para atrás (ver la corrección al final).
* **Qué vigila, por hora:**

  | Evento | Umbral | Qué sugiere |
  |---|---|---|
  | `authn_login_fail` | 30 | fuerza bruta o rociado de contraseñas |
  | `authn_login_fail` desde direcciones distintas | 10 | ataque distribuido |
  | `authn_login_lock` | 5 | insistencia contra cuentas bloqueadas |
  | `authn_mfa_fail` | 10 | alguien con la contraseña probando códigos |
  | `authn_reauth_fail` | 10 | sesión robada intentando una operación sensible |
  | `authn_password_change_fail` | 3 | códigos de recuperación adivinados |
  | `excess_rate_limit_exceeded` | 20 | volumen frenado por los topes |
  | `csrf_rejected` | 10 | intento de CSRF |
  | `origin_rejected` | 100 | ataque directo al origen de Render |
  | `user_created`, sin las demo | 20 | registro masivo de cuentas |

  Los umbrales quedan por encima de lo que genera una persona que se olvida la contraseña. Están pensados para el volumen de hoy y se suben si el uso crece. Más líneas de las que se pueden leer en una corrida (5000) también es una alerta.
* **Cómo avisa:** si algo pasa su umbral, abre el issue "Alerta de seguridad en el registro", o comenta en el que ya esté abierto. GitHub avisa por mail y en la app. El issue no se cierra solo: lo cierra quien lo revisó. Lleva solo conteos y la ventana; las direcciones y las cuentas se buscan en el registro de Render. La guía de qué hacer está en [docs/alertas-de-seguridad.md](../alertas-de-seguridad.md).
* **Si no puede leer el registro:** abre otro issue, "Alertas de seguridad: no se pudo leer el registro", y el workflow falla. Un vigilante que deja de mirar sin avisar es peor que no tener ninguno. Ese issue se cierra solo en la primera lectura correcta.
* **Separación de permisos:** el trabajo que tiene la clave de Render no puede escribir en el repositorio. El que abre issues no ve la clave. La clave está en el entorno `produccion`, que solo admite `main`.
* **La clave:** una clave de Render de un solo espacio de trabajo y de solo lectura, nunca una clásica. Una clásica tiene los permisos de la persona en todos sus espacios de trabajo.
* **La respuesta de Render** se valida como cualquier dato de un tercero, con tiempo máximo, reintento con espera y un tope de tamaño (`shared/infrastructure/http.py`). Una línea que no tiene la forma de un evento de Rinde se ignora.

## Consecuencias

* Positivas:
  * Un ataque en curso se ve dentro de la hora, sin que nadie esté mirando el registro.
  * No hay terceros nuevos ni datos personales fuera de Render.
  * Comprometer la API no apaga el vigilante.
* Negativas y costos aceptados:
  * **Hasta una hora de demora**, más lo que GitHub demore la corrida, que pueden ser horas. Ninguna hora queda sin revisar salvo que pasen más de 48 horas sin una corrida buena, y en ese caso la corrida lo advierte.
  * **La clave de Render vive en GitHub.** Es de solo lectura, pero lee los logs, que tienen direcciones IP. Si se filtra, se revoca en Render, que la anula al instante.
  * **Los conteos son públicos.** Un atacante puede ver que su ataque se detectó. Se acepta: no le dice nada que le sirva para seguir.
  * **Los umbrales son fijos y a ojo.** No hay línea de base histórica; se ajustan con el uso.
  * **GitHub desactiva los workflows programados de un repositorio público tras 60 días sin actividad.** Se reactiva desde Actions, como el respaldo.
* Riesgos y cómo se mitigan:
  * **El vigilante deja de funcionar en silencio** (clave vencida, cambio en la API de Render): issue propio y workflow en rojo.
  * **El vigilante mira el servicio equivocado** (un identificador mal copiado devolvería cero líneas, que se leen como una hora tranquila): antes de leer, cada corrida confirma con `GET /v1/services/{id}` que el servicio existe y es del espacio de trabajo configurado, y la salida dice cuántas líneas leyó. No se alerta por una hora sin líneas porque en el plan Hobby la API se duerme si nadie la usa, y eso es normal.
  * **Un dato personal termina en el issue:** el informe se arma solo con conteos y un test verifica que no aparezcan direcciones ni identificadores.
  * **Un evento cambia de nombre en la API:** un test compara cada regla con el catálogo.

## Corrección: ponerse al día después de una demora (2026-12-19)

El diseño suponía que GitHub corre el workflow programado a horario o, como mucho, saltea una corrida suelta. En el primer día pasó otra cosa: de seis corridas horarias corrió una, y el respaldo diario, programado para las 07:43, viene corriendo entre las 14 y las 18. La documentación de GitHub avisa que las corridas programadas se pueden demorar o descartar con carga alta. Con "revisar la hora anterior", cada corrida perdida era una hora sin mirar.

Además, la primera falla real (un issue "no se pudo leer el registro" a las 00:28) no decía el motivo, y la siguiente corrida que leyó bien lo cerró sin que se supiera qué pasó.

Cambios:

* **Cada corrida revisa desde la última corrida buena.** El workflow busca, con permiso de solo lectura sobre Actions, cuándo empezó la última corrida que terminó en verde (leyó el registro, con alerta o sin ella). El código revisa cada hora completa desde esa, por separado: los umbrales siguen siendo por hora, no se suman horas. Si esa corrida empezó justo antes del cambio de hora, se revisa una hora dos veces: se prefiere repetir a saltear.
* **Hasta 48 horas para atrás.** Render guarda 7 días, pero dos días sin ninguna corrida buena ya es un problema que se tiene que ver. Lo que quede afuera se advierte en la corrida.
* **Si una hora no se puede leer, la corrida entera cuenta como fallida**, así la próxima vuelve a revisar todas.
* **El issue detalla hasta 10 horas con alerta** y nombra el resto: GitHub corta el cuerpo de un issue a los 65536 caracteres.
* **La falla dice el motivo** (sin respuesta, error de red, el código HTTP, respuesta inválida), sin la dirección, que lleva los identificadores de Render.
* **Se insiste más antes de dar por caída a Render:** tres intentos con espera de 2 y 4 segundos. Nadie espera esta respuesta, a diferencia de las cotizaciones.

Alternativa descartada: disparar el workflow desde el Cron Trigger del Worker de Cloudflare, que sí es puntual (ADR-0036). Pondría en Cloudflare un token con permiso para disparar workflows. Ponerse al día resuelve lo mismo sin un secreto nuevo.

## Supuestos y datos faltantes

* **La API de logs está disponible en el plan Hobby.** Lo confirmó la primera corrida, el 18 de diciembre de 2026.
* **Se supone que el filtro `text=rinde.api` de Render trae todas las líneas de seguridad.** El código igual valida cada línea; si el filtro trajera de más, solo se leen más páginas.

## Referencias

* OWASP Top 10 2021, A09: Security Logging and Monitoring Failures.
* OWASP ASVS 5.0, V16: Security Logging and Error Handling.
* Render, API de logs: https://api-docs.render.com/reference/list-logs
* Render, retención de logs: https://render.com/docs/logging
* Render, claves de la API: https://render.com/docs/api-keys
* ADR-0035, ADR-0033 (el mismo patrón de aviso en un issue).
