import React from "react";

/** The logo with its gold bar as a separate piece, so the bar can be lowered into the mould. */
function CastingMark({ className }: { className: string }) {
  return (
    <svg viewBox="0 -170 480 570" className={`h-52 w-auto sm:h-64 ${className}`} aria-hidden="true">
      <path className="mould" fill="var(--color-ivory)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path className="bar" fill="var(--color-gold)" d="M90 0H310L226 250H174Z" />
    </svg>
  );
}

const screen = "fixed inset-0 z-50 flex flex-col items-center justify-center bg-maroon text-ivory";

/** Shown while the server is still fetching: the bar keeps dropping until the page arrives. */
export function LoadingScreen() {
  return (
    <div className={screen} role="status">
      <CastingMark className="casting-loop" />
      <p className="mt-8 text-lg font-medium">Loading today&rsquo;s rates…</p>
    </div>
  );
}

/** The opening: one drop of the bar over a page that is already there. Once per visit, and CSS only, so it can't get stuck. */
export function Splash() {
  return (
    <div className={`splash pointer-events-none ${screen}`} aria-hidden="true">
      <CastingMark className="casting-once" />
    </div>
  );
}

/** Runs before the first paint: marks repeat views in the same visit, which skip the opening. */
export const SPLASH_SCRIPT = `try{if(sessionStorage.vmdSeen)document.documentElement.classList.add("seen");sessionStorage.vmdSeen=1}catch(e){}`;
