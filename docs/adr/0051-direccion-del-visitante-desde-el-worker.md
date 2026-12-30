# ADR-0051: El Worker le informa a la API la dirección del visitante

* **Estado:** Aceptado. Corrige un supuesto de [ADR-0032](0032-secreto-entre-worker-y-api.md)
* **Fecha:** 2026-12-30

## Contexto

Los límites por dirección (ADR-0007, ADR-0028) y el registro de seguridad (ADR-0035) necesitan la dirección del visitante. La API la tomaba de `CF-Connecting-IP`, y ADR-0032 suponía que esa cabecera la conservaba en los pedidos que el Worker hace a Render.

El supuesto era falso. Render también está detrás de Cloudflare, y en un pedido que un Worker hace a otra zona, Cloudflare pone en esa cabecera una dirección fija, `2a06:98c0:3600::103`. El registro de seguridad de producción lo confirmó.

Para la API, entonces, todos los visitantes eran uno solo:

* Los topes por dirección se compartían: 30 ingresos fallidos en 15 minutos, 5 registros y 3 demos por hora, entre todos. Una sola persona podía dejar a las demás sin poder ingresar.
* El registro de seguridad no permitía distinguir de dónde venía un ataque.

El límite por cuenta no depende de la dirección y siguió funcionando.

## Opciones consideradas

### Opción A: una cabecera propia que escribe el Worker
* Pros: el Worker recibe la dirección real directo del borde de Cloudflare. Ningún intermediario conoce ni reescribe una cabecera propia. La cubre el secreto de origen que ya existe.
* Contras: una cabecera más que mantener igual en los dos lados.

### Opción B: usar `X-Forwarded-For`
* Pros: es una cabecera conocida.
* Contras: es una cadena a la que cada proxy le agrega algo, y el primer valor lo puede escribir el visitante. Confiar en ella pide contar saltos que dependen de Render y de Cloudflare.

### Opción C: que `CF-Connecting-IP` llegue intacta
* Contras: Cloudflare no deja que un Worker la modifique, y Render no usa una zona propia de este proyecto.

## Decisión

Opción A.

* El Worker copia `CF-Connecting-IP` del pedido que recibe a `X-Rinde-Client-IP`, y pisa la que mande el visitante. Si no hay dirección, borra la cabecera: una inventada nunca pasa.
* La API usa primero `X-Rinde-Client-IP` y la valida como cualquier entrada. Las cabeceras anteriores quedan como alternativa.
* Se puede confiar en ella por el secreto de origen: en producción, la API rechaza todo pedido que no venga del Worker.

## Consecuencias

* Positivas: cada visitante tiene su propia cuenta de intentos, y el registro de seguridad guarda su dirección.
* Negativas / costos aceptados:
  * **Ventana del despliegue.** El CD publica la API antes que el Worker. Durante esos minutos, el Worker anterior deja pasar una `X-Rinde-Client-IP` inventada, y se podrían esquivar los límites por dirección. Se acepta en vez de separarlo en dos despliegues: dura minutos, el límite por cuenta sigue en pie y sin la cabecera la API se comporta como antes. Lo mismo vale si se vuelve atrás solo el Worker.
  * Si el Worker dejara de mandar la cabecera, los visitantes volverían a compartir los topes sin que nada falle. Lo cuida un test del Worker, y se nota en el registro de seguridad: aparece `2a06:98c0:3600::103` en `source_ip`.

## Referencias

* [ADR-0007](0007-autenticacion.md), [ADR-0028](0028-cuenta-demo.md), [ADR-0035](0035-registro-de-eventos-de-seguridad.md).
* Cloudflare, [HTTP headers: CF-Connecting-IP in Worker subrequests](https://developers.cloudflare.com/fundamentals/reference/http-headers/).
