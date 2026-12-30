# Alertas de seguridad

Cada hora, el workflow `alertas-de-seguridad.yml` lee en Render los eventos de seguridad de las horas que faltan revisar: todas las horas completas desde la última corrida que leyó bien, hasta 48 horas para atrás. GitHub a veces demora las corridas programadas por horas, y así ninguna hora queda sin mirar. Si alguno pasa su umbral, abre el issue "Alerta de seguridad en el registro" o comenta en el que ya esté abierto. El porqué y los umbrales están en [ADR-0040](adr/0040-alertas-de-seguridad.md).

## Configuración (una sola vez)

1. **Crear la clave en Render.** Ir a Account Settings, API Keys, y crear una clave nueva:
   * espacio de trabajo: el de Rinde;
   * permisos: "Read only".
   
   Nunca usar una clave clásica: tiene tus permisos en todos tus espacios de trabajo. Render muestra la clave una sola vez.
2. **Guardarla en GitHub.** En el repositorio, Settings, Environments, `produccion`:
   * secreto `RENDER_API_KEY`: la clave del paso 1;
   * variable `RENDER_OWNER_ID`: el identificador del espacio de trabajo (empieza con `tea-`, está en la dirección del panel de Render);
   * variable `RENDER_SERVICE_ID`: el identificador del servicio de la API (empieza con `srv-`, está en la dirección de su página).
3. **Probarlo.** En Actions, "Alertas de seguridad", "Run workflow" sobre `main`. Tiene que terminar en verde y decir, en el paso Revisar, cuántas líneas leyó y "Sin alertas". Cero líneas puede ser normal: en el plan gratuito Render duerme la API si nadie la usa. Que el identificador del servicio sea el correcto lo confirma el propio paso, que antes de leer verifica que el servicio exista y sea del espacio de trabajo configurado.

## Si llega un issue "Alerta de seguridad en el registro"

El issue dice qué eventos pasaron su umbral y en qué hora (UTC; en Argentina son tres horas menos). No muestra direcciones ni cuentas porque el repositorio es público. Para verlas:

1. En Render, abrir el servicio de la API, Logs.
2. Elegir la ventana del issue y filtrar por el nombre del evento, por ejemplo `authn_login_fail`.
3. Mirar el campo `source_ip` (desde dónde) y el identificador que sigue al nombre del evento (contra qué cuenta).

Qué hacer según lo que se ve:

| Evento | Si viene de pocas direcciones | Si viene de muchas |
|---|---|---|
| `authn_login_fail`, `authn_login_lock` | Los topes ya las frenan. Si sigue, bloquear la dirección en Cloudflare (Security, WAF, regla por IP). | Rociado distribuido. Activar el modo "Under Attack" de Cloudflare mientras dure. |
| `authn_mfa_fail`, `authn_reauth_fail` | Alguien tiene la contraseña o una sesión de esa cuenta. No hay forma de avisarle (no hay email, ADR-0007): queda registrado y los topes frenan los códigos. | Igual, para cada cuenta. |
| `authn_mfa_lock` | Alguien tiene la contraseña de esa cuenta y ya probó 20 códigos en un día. Los códigos quedan frenados hasta 24 horas ([ADR-0050](adr/0050-tope-diario-del-segundo-factor.md)). Bloquear la dirección en Cloudflare. | Igual, para cada cuenta. |
| `authn_password_change_fail` | Alguien prueba códigos de recuperación. Bloquear la dirección en Cloudflare. | Activar "Under Attack". |
| `origin_rejected` | Un escáner que encontró la dirección de Render. La API ya lo rechaza; sin acción si no sigue. | Ataque al origen, que no pasa por Cloudflare. Si satura la API, es el riesgo 5 del [modelo de amenazas](modelo-de-amenazas.md): lo cierra una instancia paga. |
| `csrf_rejected` | Un cliente roto o un intento de CSRF. Revisar `request_uri`. | Revisar si hay un sitio que manda formularios a Rinde. |
| `excess_rate_limit_exceeded`, `user_created` | Un bot. Bloquear la dirección en Cloudflare. | Activar "Under Attack". |
| Conteos parciales | Hubo más de 5000 eventos en la hora: es un ataque de volumen. Revisar qué evento domina en Render. | |

Al terminar, cerrar el issue con un comentario de qué se vio y qué se hizo. Si el umbral resultó bajo para el uso normal, subirlo en `backend/src/rinde/monitoring/application/security_alerts.py` con un PR.

## Si llega un issue "Alertas de seguridad: no se pudo leer el registro"

Las horas pendientes se revisan solas en la próxima corrida que lea bien, hasta 48 horas para atrás. Si el issue sigue abierto después de un par de horas, abrir la corrida enlazada y mirar el motivo en el paso Revisar:

* **Falta una variable de entorno:** completar la configuración de arriba.
* **"El servicio configurado no existe" o "es de otro espacio de trabajo":** `RENDER_SERVICE_ID` o `RENDER_OWNER_ID` están mal copiados. Corregirlos en el entorno `produccion`.
* **"Render respondió HTTP 401" o "403":** la clave está revocada o no tiene permiso. **"No respondió a tiempo", "error de red" o un 5xx:** Render está caído; si se repite, mirar https://status.render.com. En los dos casos, probar la clave desde la terminal:

  ```sh
  curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $RENDER_API_KEY" \
    "https://api.render.com/v1/logs?ownerId=$RENDER_OWNER_ID&resource=$RENDER_SERVICE_ID&limit=1"
  ```

  Un 401 es la clave: crear otra y reemplazar el secreto. El issue se cierra solo con la próxima lectura correcta.

## Si la clave se filtra

Revocarla en Render (Account Settings, API Keys): se anula en el momento. Crear otra y reemplazar el secreto en GitHub. Es de solo lectura, pero lee los logs, que tienen direcciones IP.
