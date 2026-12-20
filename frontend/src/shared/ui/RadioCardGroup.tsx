import type { CSSProperties } from "react";
import { Label, RadioButton, RadioField, RadioGroup } from "react-aria-components";

import { cx } from "./cx";
import { Icon, type IconName } from "./Icon";
import styles from "./RadioCardGroup.module.css";

export interface RadioCardOption<T extends string> {
  id: T;
  label: string;
  icon: IconName;
  /** Una línea corta para cuando el nombre solo no alcanza, como ejemplos. */
  description?: string;
}

interface RadioCardGroupProps<T extends string> {
  label: string;
  options: readonly RadioCardOption<T>[];
  value: T;
  onChange: (value: T) => void;
}

/**
 * Selección única entre pocas opciones que se reconocen mejor con un ícono,
 * como el tipo de cuenta. Es un grupo de radios: flechas para moverse y el
 * check confirma la elección sin depender del color.
 */
export function RadioCardGroup<T extends string>({
  label,
  options,
  value,
  onChange,
}: RadioCardGroupProps<T>) {
  return (
    <RadioGroup
      value={value}
      onChange={(selected) => {
        const option = options.find((candidate) => candidate.id === selected);
        if (option) {
          onChange(option.id);
        }
      }}
      className={cx(styles.group)}
    >
      <Label className={cx(styles.legend)}>{label}</Label>
      {/* La cantidad de opciones fija las columnas cuando entran todas en una
          fila (ver RadioCardGroup.module.css). */}
      <div
        className={cx(styles.options)}
        style={{ "--rinde-option-count": String(options.length) } as CSSProperties}
      >
        {options.map((option) => (
          <RadioField key={option.id} value={option.id}>
            <RadioButton className={cx("state-layer", styles.card)}>
              {({ isSelected }) => (
                <>
                  <span className={cx(styles.icon)}>
                    <Icon name={option.icon} size={24} />
                  </span>
                  <span className={cx(styles.text)}>
                    <span className={cx(styles.label)}>{option.label}</span>
                    {option.description === undefined ? null : (
                      <span className={cx(styles.description)}>{option.description}</span>
                    )}
                  </span>
                  <span className={cx(styles.check)}>
                    {isSelected ? <Icon name="check" size={18} /> : null}
                  </span>
                </>
              )}
            </RadioButton>
          </RadioField>
        ))}
      </div>
    </RadioGroup>
  );
}
