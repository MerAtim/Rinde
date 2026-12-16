import { TextField } from "../../shared/ui/TextField";

interface TwoFactorCodeFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  description?: string;
  errorMessage?: string;
  isDisabled?: boolean;
  autoFocus?: boolean;
}

/**
 * Campo para el código de 6 dígitos de la app de autenticación.
 *
 * Teclado numérico en el celular y `one-time-code`, para que el navegador o
 * el gestor de contraseñas lo puedan completar. No se limita a números
 * mientras se escribe: el servidor acepta espacios y guiones, como "123 456",
 * y es quien decide si vale.
 */
export function TwoFactorCodeField({ isDisabled = false, ...props }: TwoFactorCodeFieldProps) {
  return (
    <TextField
      {...props}
      inputMode="numeric"
      autoComplete="one-time-code"
      maxLength={16}
      isRequired
      validationBehavior="aria"
      isDisabled={isDisabled}
    />
  );
}
