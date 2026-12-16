import { encode } from "uqr";

import { cx } from "./cx";
import styles from "./QrCode.module.css";

interface QrCodeProps {
  /** Lo que lleva el código, por ejemplo un enlace otpauth://. */
  value: string;
  /** Qué es, para quien no lo ve. */
  label: string;
}

// Cuatro módulos de margen: la zona de silencio que pide la norma para que
// los lectores encuentren el borde del código.
const QUIET_ZONE = 4;

/**
 * Código QR dibujado como SVG. Un solo trazo con todos los módulos oscuros, en
 * vez de un rectángulo por módulo: el DOM queda chico y no aparecen líneas
 * finas entre módulos vecinos. Los colores salen de los tokens: siempre oscuro
 * sobre claro, también en el tema oscuro.
 */
export function QrCode({ value, label }: QrCodeProps) {
  const { data, size } = encode(value, { ecc: "M", border: QUIET_ZONE });
  const path = data
    .flatMap((row, y) => row.map((dark, x) => (dark ? `M${String(x)} ${String(y)}h1v1h-1z` : "")))
    .join("");

  return (
    <svg
      className={cx(styles.qr)}
      viewBox={`0 0 ${String(size)} ${String(size)}`}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
    >
      <rect className={cx(styles.light)} width={size} height={size} />
      <path className={cx(styles.dark)} d={path} />
    </svg>
  );
}
