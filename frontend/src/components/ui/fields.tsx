import {
  forwardRef,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

const control =
  "block w-full rounded-md border-0 px-3 py-2 text-sm shadow-sm ring-1 ring-inset ring-slate-300 " +
  "focus:ring-2 focus:ring-inset focus:ring-indigo-600 disabled:bg-slate-100";

interface FieldWrapperProps {
  label: string;
  error?: string;
  hint?: string;
  htmlFor: string;
  children: ReactNode;
}

function FieldWrapper({ label, error, hint, htmlFor, children }: FieldWrapperProps) {
  return (
    <div>
      <label htmlFor={htmlFor} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <div className="mt-1">{children}</div>
      {hint && !error && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      {error && (
        <p role="alert" className="mt-1 text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

type Common = { label: string; error?: string; hint?: string; name: string };

export const TextField = forwardRef<
  HTMLInputElement,
  Common & InputHTMLAttributes<HTMLInputElement>
>(function TextField({ label, error, hint, id, name, className = "", ...props }, ref) {
  const fieldId = id ?? name;
  return (
    <FieldWrapper label={label} error={error} hint={hint} htmlFor={fieldId}>
      <input
        ref={ref}
        id={fieldId}
        name={name}
        aria-invalid={error ? true : undefined}
        className={`${control} ${error ? "ring-red-400" : ""} ${className}`}
        {...props}
      />
    </FieldWrapper>
  );
});

export const TextAreaField = forwardRef<
  HTMLTextAreaElement,
  Common & TextareaHTMLAttributes<HTMLTextAreaElement>
>(function TextAreaField({ label, error, hint, id, name, ...props }, ref) {
  const fieldId = id ?? name;
  return (
    <FieldWrapper label={label} error={error} hint={hint} htmlFor={fieldId}>
      <textarea ref={ref} id={fieldId} name={name} rows={3} className={control} {...props} />
    </FieldWrapper>
  );
});

export const SelectField = forwardRef<
  HTMLSelectElement,
  Common & SelectHTMLAttributes<HTMLSelectElement>
>(function SelectField({ label, error, hint, id, name, children, ...props }, ref) {
  const fieldId = id ?? name;
  return (
    <FieldWrapper label={label} error={error} hint={hint} htmlFor={fieldId}>
      <select ref={ref} id={fieldId} name={name} className={control} {...props}>
        {children}
      </select>
    </FieldWrapper>
  );
});
