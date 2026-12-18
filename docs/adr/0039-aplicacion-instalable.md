# ADR-0039: Aplicación instalable con un service worker propio que guarda solo el código

* **Estado:** Aceptado
* **Fecha:** 2026-12-18

## Contexto

Rinde se usa sobre todo desde el celular, para anotar un gasto en el momento. Hoy se abre como una pestaña más: sin ícono propio, entre otras pestañas, y sin red muestra la página de error del navegador. Una aplicación web progresiva (PWA) resuelve las dos cosas: se instala con su ícono, abre en su propia ventana y puede arrancar sin conexión.

Restricciones:

* Son datos financieros. Una copia en el dispositivo queda al alcance de cualquiera que lo use, sobrevive al cierre de sesión si no se borra bien, y puede mostrar a una persona los datos de otra en un equipo compartido. La app ya descarta los datos en memoria cuando cambia quién está en la sesión (`queryClient.ts`); una caché persistente abriría otra puerta.
* La CSP solo permite recursos propios (`default-src 'self'`, [ADR-0010](0010-excepciones-de-la-csp.md)).
* La CI corre `npm audit` y falla con avisos de seguridad abiertos.
* Un service worker mal hecho sirve una versión vieja de la app después de un despliegue, incluso una que tenía un error de seguridad corregido.

Hechos verificados el 2026-12-18:

* `vite-plugin-pwa` 2.0.0, la herramienta habitual para Vite, admite Vite 8. Instalada en una carpeta aparte suma 340 paquetes (la mayoría de `workbox-build`) y `npm audit` informa 4 avisos moderados (`glob`, `minimatch`).
* `vite preview` responde los archivos con `Vary: Origin`; producción (Cloudflare) no lo hace.
* TanStack Query 5 arranca suponiendo que hay red y solo cambia con los eventos `online` y `offline`: no lee `navigator.onLine` al iniciar.

## Opciones consideradas

### Opción A: solo el manifest, sin service worker

* Pros: no hay caché que pueda quedar vieja; casi nada que mantener.
* Contras: sin red, la app instalada abre la página de error del navegador.

### Opción B: service worker que guarda el código y también las respuestas de la API

* Pros: se pueden ver los datos sin conexión.
* Contras: los datos financieros quedan guardados en el dispositivo, fuera de la sesión. Hay que borrarlos al cerrar sesión, al cambiar de usuario y al borrar la cuenta, y además resolver los conflictos al volver la red. Es el riesgo que la restricción principal descarta.

### Opción C: service worker que guarda solo el código, generado con `vite-plugin-pwa`

* Pros: herramienta conocida y documentada.
* Contras: 340 paquetes de build y avisos de seguridad abiertos, que la CI rechazaría; para usarla habría que sumar excepciones al `npm audit`. Workbox resuelve mucho más de lo que hace falta acá.

### Opción D: service worker que guarda solo el código, escrito a mano

* Pros: ninguna dependencia nueva. Son unas 150 líneas en `frontend/sw/`, tipadas y con tests, que un revisor lee de una vez. La regla de qué se intercepta está aislada en una función pura.
* Contras: lo mantenemos nosotros, incluidos los detalles que Workbox ya resolvió, como `Vary`.

## Decisión

Opción D. Un service worker escrito a mano que guarda solo el código de la app y nunca toca la API.

* **Qué se guarda:** la cáscara. Son `index.html`, el chunk de entrada con lo que importa de forma estática, su CSS, las tipografías del alfabeto latino básico, `theme-init.js`, el manifest y el ícono. La lista la arma el build (`vite-plugins/serviceWorker.ts`) y la escribe dentro de `/sw.js`. Las pantallas diferidas y los demás alfabetos se guardan cuando se usan. Como sus nombres llevan el hash del contenido, una copia nunca queda vieja.
* **Qué no se guarda:** nada de `/api/`, ni siquiera una descarga que llega como navegación (exportar los datos). Lo que devuelve la API sigue viviendo solo en la memoria de la pestaña, como sin service worker. No hay nada que borrar al cerrar sesión.
* **Páginas:** primero la red. La copia guardada se usa solo si no hay red, así que con conexión siempre llega la versión desplegada. Lo que llega de la red no reemplaza a la cáscara guardada, que queda coherente con sus archivos.
* **Actualización:** la lista lleva un hash que cambia con cada despliegue con código nuevo. El navegador ve un `/sw.js` distinto, instala la versión nueva, la activa enseguida y esta borra la caché anterior. `/sw.js` se sirve con `Cache-Control: no-cache`. Una pestaña abierta con la versión anterior que pide una pantalla que ya no existe se recarga con el mecanismo que ya existía (`staleChunks.ts`).
* **Sin red:** si no hay red al abrir, la pantalla de arranque dice "Sin conexión a internet" en lugar de "Despertando el servidor". Si la red se corta con la app abierta, queda lo que se ve, con un aviso de que puede no estar al día y de que nada se guarda hasta que vuelva. Para avisar se usa `navigator.onLine` y no el estado de TanStack Query, que al arrancar supone que hay red. No se cambia ese valor por defecto de TanStack: si `navigator.onLine` se equivoca, un aviso de más es inofensivo, y los pedidos frenados para siempre no. Al volver la red, la sesión se pide de nuevo enseguida.
* **Instalar:** una sección en Configuración. Donde el navegador ofrece el diálogo (Chrome, Edge, Samsung Internet), muestra un botón; en Safari y Firefox explica el camino por el menú.
* **Ícono:** la R de la marca (Lexend 600, como contorno, sin depender de la tipografía) en `primary` sobre `surface`. Los SVG son la fuente; los PNG se generan con `npm run generate:icons` usando el Chromium de Playwright. Los colores del manifest, del HTML y del ícono se atan a `tokens.css` con un test.
* **Desarrollo y pruebas:** el service worker se registra solo en el build. Las pruebas de maquetado lo bloquean; `e2e/pwa.spec.ts` lo habilita y verifica que no guarda nada de la API y que la app abre sin red.

## Consecuencias

* La app se instala en Android, iOS y escritorio, y abre sin red con una explicación en lugar de un error.
* Sin red no se ven datos: es el precio de no guardarlos en el dispositivo. Si algún día se quisiera consultar sin conexión, hace falta otro ADR que resuelva el cifrado y el borrado de esa copia.
* Hay código de infraestructura propio que mantener. Si crece más allá de guardar la cáscara (notificaciones push, sincronización en segundo plano), conviene revisar esta decisión y evaluar Workbox de nuevo.
* El manifest no se traduce: el estándar no lo prevé de forma portable. El nombre "Rinde" es el mismo en los dos idiomas y la descripción queda en español, el idioma por defecto.
* Las cabeceras de `/sw.js` tienen que mantenerse en `public/_headers`. En nginx las cubre la regla general sin caché.

## Referencias

* [Web App Manifest (W3C)](https://www.w3.org/TR/appmanifest/)
* [Service Workers (W3C)](https://www.w3.org/TR/service-workers/)
* [Offline fallback page (web.dev)](https://web.dev/articles/offline-fallback-page)
* [Maskable icons (web.dev)](https://web.dev/articles/maskable-icon)
* [TanStack Query: Network mode y onlineManager](https://tanstack.com/query/v5/docs/framework/react/guides/network-mode)
