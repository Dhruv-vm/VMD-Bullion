import React from "react";
import Image from "next/image";
import type { Festival } from "../../lib/festivals";
import { wrap } from "./Section";

const ink = (festival: Festival) => (festival.ink === "maroon" ? "text-maroon" : "text-ivory");

/* The day's colour, lit from behind the picture (.festive in globals.css) */
const backdrop = (festival: Festival) => ({ backgroundColor: festival.background, "--glow": festival.ink === "maroon" ? "#FBE0A8" : `oklch(from ${festival.background} calc(l + 0.1) calc(c * 1.2) h)` }) as React.CSSProperties;

export function Logo({ festival, className }: { festival: Festival; className: string }) {
  return <Image src={`/brand/vmd-logo-one-line-on-${festival.ink === "maroon" ? "ivory" : "dark"}.svg`} alt="VMD Bullion" width={128} height={20} priority unoptimized style={{ width: "auto" }} className={className} />;
}

/* The drawings are 640 x 240 and keep the main thing at the bottom right. A banner shows the lower 150, so the picture is 160% of its height. */
export function Picture({ festival, className, hasRoom = false }: { festival: Festival; className: string; hasRoom?: boolean }) {
  return (
    <picture>
      {hasRoom && festival.wide ? <source media="(min-width: 80rem)" srcSet={`/festivals/${festival.wide}.svg`} /> : null}
      <img src={`/festivals/${festival.picture}.svg`} alt="" width={640} height={240} className={`absolute bottom-0 w-auto max-w-none ${className}`} />
    </picture>
  );
}

/** On a phone: a strip between the rate, with all that is said about it, and the weights. */
export function FestivalStrip({ festival }: { festival: Festival }) {
  return (
    <aside data-metal="gold" aria-label={festival.name} style={backdrop(festival)} className={`festive relative isolate -mx-4 mt-8 flex min-h-36 flex-col justify-center overflow-hidden px-4 py-3 sm:-mx-8 sm:px-8 lg:hidden ${ink(festival)}`}>
      <div className="absolute inset-y-0 right-0 -z-10 w-[46%] overflow-hidden [mask-image:linear-gradient(to_right,transparent,#000_16%)]">
        <Picture festival={festival} className="right-0 h-[160%]" />
      </div>
      <Logo festival={festival} className="h-4 self-start" />
      <p className="mt-2 max-w-[9em] text-balance font-display text-xl font-bold leading-[1.1] tracking-tight sm:max-w-none">{festival.wish}</p>
      <p lang={festival.lang} className="mt-1 max-w-[53%] text-[0.8125rem] font-medium leading-snug">{festival.line}</p>
    </aside>
  );
}

/** On a computer: a stage the full width of the window, under the rate and in the first screenful, low enough that the prices start there too. */
export function FestivalStage({ festival }: { festival: Festival }) {
  return (
    <aside data-metal="gold" aria-label={festival.name} style={backdrop(festival)} className={`festive relative isolate hidden h-52 overflow-hidden lg:block xl:h-56 ${ink(festival)}`}>
      <div className="absolute inset-y-0 right-0 -z-10 w-[58%] overflow-hidden [mask-image:linear-gradient(to_right,transparent,#000_12%)]">
        <Picture festival={festival} hasRoom className="right-0 h-[160%]" />
      </div>
      <div className={`${wrap} flex h-full flex-col justify-center`}>
        <Logo festival={festival} className="h-5 self-start" />
        <p className="mt-4 max-w-[13em] text-balance font-display text-[2.25rem] font-bold leading-[1.04] tracking-[-0.04em] xl:text-[2.75rem]">{festival.wish}</p>
        <p lang={festival.lang} className="mt-2.5 text-lg font-medium">{festival.line}</p>
      </div>
    </aside>
  );
}

/** The opening on a festival, in place of the logo. Upright screens have the picture below the wish, wide ones beside it. */
export function FestivalGreeting({ festival }: { festival: Festival }) {
  const hasLongWord = festival.wish.split(" ").some((word) => word.length > 11);
  return (
    <div aria-hidden="true" style={backdrop(festival)} className={`festive splash greeting pointer-events-none fixed inset-0 isolate z-50 overflow-hidden ${ink(festival)}`}>
      <div className="absolute inset-0 -z-10 overflow-hidden [--h:max(68svh,127vw)] landscape:left-[45%] landscape:[--h:100svh] landscape:[mask-image:linear-gradient(to_right,transparent,#000_16%)]">
        <Picture festival={festival} className="left-[calc(50%_-_var(--h)*2.2708)] h-(--h) portrait:[mask-image:linear-gradient(to_bottom,transparent_10%,#000_26%)] landscape:left-auto landscape:right-0" />
      </div>
      <div className="flex flex-col items-center px-6 pt-[calc(9svh+env(safe-area-inset-top))] text-center landscape:h-full landscape:max-w-[58%] landscape:items-start landscape:justify-center landscape:pl-[7vw] landscape:pt-0 landscape:text-left">
        <Logo festival={festival} className="h-7 lg:h-9" />
        <p className={`mt-[5svh] text-balance font-display font-bold leading-[1.02] tracking-[-0.04em] ${hasLongWord ? "max-w-[9em] text-[clamp(1.75rem,min(9.4vw,8svh),3.6rem)]" : "max-w-[7.5em] text-[clamp(2rem,min(11.5vw,9svh),5.25rem)]"}`}>{festival.wish}</p>
        <p lang={festival.lang} className="mt-[2.5svh] text-lg font-medium lg:text-2xl">{festival.line}</p>
      </div>
    </div>
  );
}
