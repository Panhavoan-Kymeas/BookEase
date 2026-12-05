import type { ButtonHTMLAttributes } from "react";

/** Small inline action for table rows and lists (confirm, cancel, refund, remove…). */
export function TextButton({
  tone = "default",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: "default" | "danger" }) {
  const colors =
    tone === "danger" ? "text-red-700 hover:bg-red-50" : "text-indigo-700 hover:bg-indigo-50";
  return (
    <button
      type={type}
      className={`rounded px-2 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-50 ${colors} ${className}`}
      {...props}
    />
  );
}
