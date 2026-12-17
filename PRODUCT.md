# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

La persona principal es un asalariado argentino. Cobra en pesos, tiene algo ahorrado en dólares (a veces en una billetera cripto), paga con tarjeta y en cuotas, y tiene gastos fijos como el alquiler y las suscripciones. Abre Rinde para contestar una pregunta concreta: ¿me rinde el sueldo este mes? Lo hace sobre todo desde el celular, en momentos cortos: al cobrar, al pagar el resumen de la tarjeta o cuando llega una alerta de presupuesto.

Quien evalúa el proyecto (reclutadores, auditores técnicos) entra por la demo, pero no es el usuario para el que se diseña.

## Product Purpose

Rinde ordena las finanzas personales en un país con varias cotizaciones del dólar e inflación alta. Registra cuentas en pesos, dólares y Bitcoin, movimientos, transferencias, cuotas, recurrentes y presupuestos, y muestra el patrimonio y el flujo de cada mes en una sola moneda de referencia.

El éxito es que gente real lo use de verdad: que cargue sus gastos todos los meses y vuelva a mirar el resumen porque le sirve para decidir.

## Positioning

* Cada monto se convierte con la cotización de su propio día y del tipo de dólar que la persona eligió (oficial, MEP, CCL, blue, tarjeta o cripto), nunca con la de hoy. Lo que no se puede convertir se muestra aparte en vez de inventarse.
* Los ingresos y gastos también se ven en pesos de hoy, ajustados con el IPC del INDEC.
* Una compra en cuotas se anota una vez y cada cuota cuenta como gasto en el mes en que vence.
* Importa el CSV del banco y el resumen PDF de Banco Macro, validado contra los saldos y totales del propio resumen.
* No pide email ni datos personales: usuario, contraseña y código de recuperación.

## Operating Context

* Resumen de la tarjeta, resumen del banco (CSV o PDF) y apps de billetera virtual (Mercado Pago, Ualá, Naranja X) como fuente de los datos.
* Cotizaciones de DolarAPI y de otras fuentes de respaldo; precio del Bitcoin de Kraken y Bitstamp; IPC del INDEC.
* El ritmo es mensual: cobro, vencimiento de la tarjeta, cierre del mes y comparación con el presupuesto.
* Demo pública en https://rinde.meratim.workers.dev, con datos inventados que se borran a las dos horas.

## Capabilities and Constraints

* Funcionalidades confirmadas: las que lista el README en "Qué hace hoy".
* Dinero sin `float`: el backend calcula y el frontend solo formatea. Todo monto lleva su moneda.
* Una transferencia entre cuentas propias no es ni gasto ni ingreso.
* Bilingüe (español de Argentina e inglés). Ningún texto visible hardcodeado.
* Hosting gratuito: la API se suspende sin tráfico y puede tardar alrededor de un minuto en despertar.
* Sin email hasta tener dominio propio.
* Términos del dominio: cuenta, movimiento, transferencia, cuota, recurrente, presupuesto, tope, alerta, cotización, dólar de referencia, pesos de hoy, patrimonio.

## Brand Commitments

* Nombre: Rinde, por la pregunta "¿me rinde el sueldo?" (ADR-0008).
* Voz: español rioplatense con voseo, directo y concreto. Explica el porqué de un número en vez de adornarlo.
* Identidad visual documentada en `docs/design-system.md` y ADR-0006.

## Evidence on Hand

* Demo con tres meses de datos inventados (ADR-0028).
* Capturas reales de la demo en `docs/capturas/`.
* No hay testimonios, métricas de uso ni usuarios reales todavía: no se inventan.

## Product Principles

* La plata no se inventa: si falta una cotización o un índice, se dice y se muestra aparte.
* El número viene con su explicación: qué dólar, de qué día y de qué fuente.
* Cargar tiene que costar poco, porque el uso sostenido depende de eso: importar, cuotas y recurrentes existen para no tipear lo mismo dos veces.
* Los datos son de la persona: puede descargarlos y borrar la cuenta cuando quiera.

## Accessibility & Inclusion

* WCAG AA como piso (ADR-0006).
* Ningún monto depende solo del color: lleva signo y flecha. Cada gráfico tiene una tabla equivalente.
* Foco siempre visible y orden de tabulación lógico; componentes sobre React Aria con pruebas de `axe-core`.
