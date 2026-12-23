import React from "react";

/** The page's full-width bands share one content width. */
export const wrap = "mx-auto w-full max-w-[84rem] px-4 sm:px-8 lg:px-12";

export const focusRing = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-maroon";

export function SectionTitle({ id, children, note }: { id: string; children: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className="mb-6">
      <h2 id={id} className="text-balance font-display text-xl font-bold leading-tight tracking-tight text-maroon sm:text-[1.75rem]">{children}</h2>
      {note ? <p className="mt-2 max-w-[70ch] text-pretty text-muted">{note}</p> : null}
    </div>
  );
}
