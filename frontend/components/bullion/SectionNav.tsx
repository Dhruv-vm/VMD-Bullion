"use client";

import React, { useEffect, useState } from "react";
import { METALS, type Metal } from "../../lib/rate-board";
import { BigPrice } from "./BigPrice";
import { wrap } from "./Section";

export const SECTIONS = [
  { id: "today", label: "Today", title: "Today’s rate" },
  { id: "live", label: "Live", title: "Live market prices" },
  { id: "next", label: "Estimate", title: "The next rate" },
  { id: "news", label: "News", title: "Today’s news" },
] as const;

/** Silver has no estimate, so that place on the page compares its prices. */
export const sectionsOf = (metal: Metal) =>
  SECTIONS.map((section) => (metal === "silver" && section.id === "next" ? { ...section, label: "Compare", title: "World price and ours" } : section));

/** Jumps between sections: along the bottom on a phone, within reach of a thumb, and along the top on wider screens. */
export function SectionNav({ metal, rateText }: { metal: Metal; rateText: string | null }) {
  const [current, setCurrent] = useState<string>(SECTIONS[0].id);

  // The section being read is the last one whose top has passed a third of the way down the screen
  useEffect(() => {
    const update = () => {
      const line = window.innerHeight / 3;
      const passed = SECTIONS.filter(({ id }) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= line);
      setCurrent((passed.at(-1) ?? SECTIONS[0]).id);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);

  return (
    <nav aria-label="Sections" className="fixed inset-x-0 bottom-0 z-20 bg-maroon-deep recolor pb-[env(safe-area-inset-bottom)] text-ivory lg:sticky lg:bottom-auto lg:top-0">
      <div className={`${wrap} flex items-center justify-between gap-8 px-0`}>
        <p className="hidden font-display text-base font-bold tracking-tight lg:block">{rateText ? <>{METALS[metal].short} <BigPrice text={rateText} /></> : null}</p>
        <ul className="grid flex-1 grid-cols-4 lg:flex lg:flex-none lg:gap-2">
          {sectionsOf(metal).map(({ id, label }) => (
            <li key={id}>
              <a
                href={`#${id}`}
                aria-current={current === id ? "true" : undefined}
                className={`flex h-14 items-center justify-center border-t-4 text-[0.95rem] font-medium focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-gold lg:px-5 ${current === id ? "border-gold text-gold" : "border-transparent hover:text-gold"}`}
              >
                {label}
              </a>
            </li>
          ))}
        </ul>
      </div>
    </nav>
  );
}
