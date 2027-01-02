import React from "react";
import type { Metal } from "../../lib/rate-board";

const CHOICES = [
  { metal: "gold", label: "Gold", chosen: "bg-true-gold", bar: "text-true-gold" },
  { metal: "silver", label: "Silver", chosen: "bg-silver", bar: "text-silver" },
] as const;

/** Gold or silver, for everything on the page that follows one metal. Each choice carries its own bar from the logo. */
export function MetalSwitch({ metal, onChange, onLight = false }: { metal: Metal; onChange: (metal: Metal) => void; onLight?: boolean }) {
  return (
    <div role="group" aria-label="Show gold or silver" className={`inline-grid grid-cols-2 border-2 ${onLight ? "border-maroon" : "border-ivory/35"}`}>
      {CHOICES.map((choice) => {
        const isChosen = choice.metal === metal;
        return (
          <button
            key={choice.metal}
            type="button"
            aria-pressed={isChosen}
            onClick={() => onChange(choice.metal)}
            className={`flex min-h-11 items-center justify-center gap-2 px-4 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-current ${isChosen ? `${choice.chosen} text-maroon` : onLight ? "text-maroon hover:bg-maroon/10" : "text-ivory hover:bg-ivory/10"}`}
          >
            <svg viewBox="0 0 22 25" className={`h-3.5 w-3 ${isChosen || onLight ? "text-maroon" : choice.bar}`} fill="currentColor" aria-hidden="true"><path d="M0 0H22L13.6 25H8.4Z" /></svg>
            {choice.label}
          </button>
        );
      })}
    </div>
  );
}
