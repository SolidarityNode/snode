import { useState } from "react";

import { useT } from "../i18n/context";

interface Props {
  label: string;
  accept?: string;
  required?: boolean;
  disabled?: boolean;
  onFile: (file: File | null) => void;
}

/**
 * File upload field with translated texts. The browser's own file input writes "Choose File" and
 * "No file chosen" in the browser's language, whatever the UI language, so the native input is
 * visually hidden (still focusable and announced with its label) and the button and file name
 * next to it come from the translation files.
 */
export function FileInput({ label, accept, required = false, disabled = false, onFile }: Props) {
  const { t } = useT();
  const [name, setName] = useState<string | null>(null);
  return (
    <label className="file-input">
      {label}
      <span className="file-input__row">
        <input
          type="file"
          className="sr-only"
          aria-label={label}
          accept={accept}
          required={required}
          disabled={disabled}
          onChange={(e) => {
            const file = e.target.files?.[0] ?? null;
            setName(file?.name ?? null);
            onFile(file);
          }}
        />
        <span className="button" aria-hidden="true">
          {t("file.choose")}
        </span>
        <span className="muted" aria-hidden="true" data-testid="file-name">
          {name ?? t("file.none")}
        </span>
      </span>
    </label>
  );
}
