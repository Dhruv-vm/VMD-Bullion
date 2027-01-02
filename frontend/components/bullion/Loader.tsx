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
    <div className={`loading ${screen}`} role="status">
      <CastingMark className="casting-loop" />
      <p className="mt-8 text-lg font-medium">Loading today&rsquo;s rates…</p>
    </div>
  );
}

/** The opening: one drop of the bar over a page that is already there. On every new visit and reload, and CSS only, so it can't get stuck. */
export function Splash({ onlyOnReload = false }: { onlyOnReload?: boolean }) {
  return (
    <div className={`splash pointer-events-none ${onlyOnReload ? "only-again" : ""} ${screen}`} aria-hidden="true">
      <CastingMark className="casting-once" />
    </div>
  );
}

/**
 * Runs before the first paint. On <html> it sets
 *   "seen"          coming back to the page within a visit, or after the loader in public/offline.html, which skips the opening
 *   "again"         a reload: on a festival the logo opens the page then, and not the whole wish once more
 *   "opens-silver"  a link that opens in silver, or a reload while silver was chosen
 * A page reloaded near its top starts exactly at the top, with the whole bar in view. Further down, the browser keeps the place.
 */
export const SPLASH_SCRIPT = `try{
var root=document.documentElement.classList,kept=sessionStorage,entry=performance.getEntriesByType("navigation")[0],isReload=!!entry&&entry.type==="reload";
var isSilver=location.search.endsWith("-silver");
if(isReload&&kept.vmdMetal)isSilver=kept.vmdMetal==="silver";
if(!isReload)kept.removeItem("vmdMetal");
if(isSilver)root.add("opens-silver");
if(kept.vmdWaited){kept.removeItem("vmdWaited");root.add("seen")}else if(isReload)root.add("again");else if(kept.vmdSeen)root.add("seen");
kept.vmdSeen=1;
if(isReload&&kept.vmdPlace==="top"){
history.scrollRestoration="manual";
if(location.hash)history.replaceState(history.state,"",location.pathname+location.search);
var toTop=function(){scrollTo(0,0)};
addEventListener("DOMContentLoaded",toTop);
addEventListener("load",function(){toTop();requestAnimationFrame(function(){toTop();history.scrollRestoration="auto"})});
}
addEventListener("pagehide",function(){try{kept.vmdPlace=scrollY<innerHeight/2?"top":""}catch(e){}});
}catch(e){}`;
