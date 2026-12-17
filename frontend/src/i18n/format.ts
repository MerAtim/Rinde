import { useMemo } from "react";
import { useTranslation } from "react-i18next";

import { isLanguage, type Language } from "./index";
import { ARGENTINA_TIME_ZONE } from "../shared/time/argentina";

// El español es el de Argentina: punto para miles, coma para decimales (docs/design-system.md).
const LOCALE_BY_LANGUAGE: Record<Language, string> = {
  es: "es-AR",
  en: "en-US",
};

/** El locale de `Intl` que corresponde al idioma elegido. */
export function useLocale(): string {
  const { i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? null;
  return isLanguage(language) ? LOCALE_BY_LANGUAGE[language] : LOCALE_BY_LANGUAGE.es;
}

/** Formatea una fecha ISO del servidor como "17 de septiembre de 2026". */
export function useDateFormatter(): (iso: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatter = new Intl.DateTimeFormat(locale, { dateStyle: "long" });
    return (iso: string) => formatter.format(new Date(iso));
  }, [locale]);
}

/**
 * Solo la hora de un instante, como "14:30", en la zona de quien mira.
 *
 * A diferencia de los montos y los movimientos, no es un dato del negocio
 * argentino: es cuándo vence algo para quien está frente a la pantalla, que
 * puede estar en cualquier país (ADR-0028).
 */
export function useLocalTimeFormatter(): (iso: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatter = new Intl.DateTimeFormat(locale, { timeStyle: "short" });
    return (iso: string) => formatter.format(new Date(iso));
  }, [locale]);
}

/**
 * Un instante del servidor (ISO con zona) como "10 nov 2026, 12:00", en la hora
 * de Argentina: es la del calendario de Rinde, viaje o no quien la mira.
 */
export function useDateTimeFormatter(): (iso: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatter = new Intl.DateTimeFormat(locale, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: ARGENTINA_TIME_ZONE,
    });
    return (iso: string) => formatter.format(new Date(iso));
  }, [locale]);
}

// Bitcoin admite 8 decimales (el satoshi); pesos y dólares, 2.
const FRACTION_DIGITS: Record<string, number> = { ARS: 2, USD: 2, BTC: 8 };
const CURRENCIES = Object.keys(FRACTION_DIGITS);

/**
 * `Intl.NumberFormat` acepta un string decimal desde ES2023, pero su tipo en
 * TypeScript todavía dice `number`. Se declara acá, en un solo lugar, en vez de
 * convertir el monto a número: esa conversión es la que pierde centavos.
 */
interface DecimalStringFormat {
  format(value: string): string;
}

function formatterFor(locale: string, currency: string): DecimalStringFormat {
  const digits = FRACTION_DIGITS[currency] ?? 2;
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }) as unknown as DecimalStringFormat;
}

/** Formatea un monto que viene del servidor como string decimal (ADR-0002). */
export function useMoneyFormatter(): (amount: string, currency: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatters = new Map(
      CURRENCIES.map((currency) => [currency, formatterFor(locale, currency)]),
    );
    return (amount: string, currency: string) =>
      (formatters.get(currency) ?? formatterFor(locale, currency)).format(amount);
  }, [locale]);
}

/**
 * Una cotización como cifra sola, sin moneda: "1.587,90". La unidad la dice el
 * encabezado de la tabla. Con la moneda, en inglés `Intl` escribe "ARS 1,587.90"
 * y dos de esas por fila no entran en un teléfono.
 */
export function useRateFormatter(): (rate: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatter = new Intl.NumberFormat(locale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }) as unknown as DecimalStringFormat;
    return (rate: string) => formatter.format(rate);
  }, [locale]);
}

/** La fecha de valor de un movimiento: "11 de septiembre", sin el año si es este. */
export function useShortDateFormatter(): (iso: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatter = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long" });
    const withYear = new Intl.DateTimeFormat(locale, {
      day: "numeric",
      month: "long",
      year: "numeric",
    });
    return (iso: string) => {
      // Una fecha sin hora se interpreta en UTC: se arma local para no correr un día.
      const [year, month, day] = iso.split("-").map(Number);
      const date = new Date(year ?? 0, (month ?? 1) - 1, day ?? 1);
      const isThisYear = date.getFullYear() === new Date().getFullYear();
      return (isThisYear ? formatter : withYear).format(date);
    };
  }, [locale]);
}

/**
 * Un mes AAAA-MM del servidor. `short` es para ejes de gráficos ("jun"), con el
 * año solo si se pide; `long`, para tablas ("junio de 2026").
 */
export function useMonthFormatter(): (
  month: string,
  style: "short" | "short-with-year" | "long",
) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatters = {
      short: new Intl.DateTimeFormat(locale, { month: "short" }),
      "short-with-year": new Intl.DateTimeFormat(locale, { month: "short", year: "2-digit" }),
      long: new Intl.DateTimeFormat(locale, { month: "long", year: "numeric" }),
    };
    return (month, style) => {
      // Se arma local, como las fechas: en UTC el primero del mes cae el día anterior.
      const [year, index] = month.split("-").map(Number);
      return formatters[style].format(new Date(year ?? 0, (index ?? 1) - 1, 1));
    };
  }, [locale]);
}

/**
 * Las marcas de un eje de dinero, abreviadas: "$ 1,2 M". El número lo calcula
 * el gráfico para ubicar la línea; nunca es un monto que se muestre como dato.
 *
 * Los datos de formato del navegador (CLDR) para es-AR no son parejos: los
 * miles de cuatro cifras salen "$5 K" y los de cinco "$ 10 k". En un mismo
 * eje eso se lee como dos unidades distintas, así que cada marca se arma con
 * el sufijo y la separación de la marca de referencia (mil y cero).
 */
export function useAxisMoneyFormatter(): (value: number, currency: string) => string {
  const locale = useLocale();
  return useMemo(() => {
    const formatterFor = (currency: string) => {
      const format = new Intl.NumberFormat(locale, {
        style: "currency",
        currency,
        notation: "compact",
        maximumFractionDigits: 1,
      });
      const thousand = format.formatToParts(1000).find((part) => part.type === "compact")?.value;
      // Sin sufijo de miles (algún locale sin abreviatura) no hay nada que emparejar.
      const zero = format.formatToParts(0);
      const gapAfterCurrency =
        zero[0]?.type === "currency" && zero[1]?.type === "literal" ? zero[1].value : "";
      return (value: number) =>
        format
          .formatToParts(value)
          .map((part, index, parts) => {
            if (part.type === "compact" && part.value.toLowerCase() === thousand?.toLowerCase()) {
              return thousand;
            }
            if (part.type === "currency" && parts[index + 1]?.type === "integer") {
              return part.value + gapAfterCurrency;
            }
            return part.value;
          })
          .join("");
    };
    const formatters = new Map(CURRENCIES.map((currency) => [currency, formatterFor(currency)]));
    return (value, currency) => (formatters.get(currency) ?? formatterFor(currency))(value);
  }, [locale]);
}
