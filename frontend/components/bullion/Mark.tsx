import React from "react";

/** The logo without its name, in the colours of the chosen metal. */
export function Mark({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 480 400" className={className} aria-hidden="true">
      <path fill="var(--color-maroon)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path fill="var(--color-ivory)" d="M90 0H310L226 250H174Z" />
    </svg>
  );
}
