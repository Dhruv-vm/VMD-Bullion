"use client";

import React, { useEffect, useRef, useState } from "react";
import { TRAP_LINK } from "../../lib/site";
import { wrap } from "./Section";
import { SECTIONS } from "./SectionNav";

const link = "underline-offset-4 hover:text-gold hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold";

/** The logo mark followed by "Bullion", as wide as the screen. On a phone only the mark, so it stays huge. */
function GiantLogo({ isCast }: { isCast: boolean }) {
  const pieces = (
    <>
      <path fill="var(--color-maroon)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path className={`footer-bar ${isCast ? "is-cast" : ""}`} fill="var(--color-ivory)" d="M90 0H310L226 250H174Z" />
    </>
  );
  return (
    <div aria-hidden="true">
      <svg viewBox="0 -12 480 330" className="block w-full lg:hidden">{pieces}</svg>
      <svg viewBox="0 -60 2779 400" className="hidden w-full lg:block">
        {pieces}
        <path fill="var(--color-maroon)" d="M891.73 204.8 901.87 182.4Q947.2 183.47 977.6 196.53Q1008 209.6 1022.93 232.53Q1037.87 255.47 1037.87 286.4Q1037.87 318.93 1023.2 344.8Q1008.53 370.67 978.67 385.33Q948.8 400 904.53 400H600L630.4 194.67L600 0H893.33Q948.8 0 980 25.87Q1011.2 51.73 1011.2 97.6Q1011.2 123.2 999.73 146.13Q988.27 169.07 961.87 184.8Q935.47 200.53 891.73 204.8ZM721.6 372.27 674.13 315.73H867.73Q888.53 315.73 900.27 305.33Q912 294.93 912 276.27Q912 258.67 899.73 247.2Q887.47 235.73 864 235.73H702.93V153.6H846.4Q862.93 153.6 874.13 143.47Q885.33 133.33 885.33 116.8Q885.33 102.93 875.47 93.6Q865.6 84.27 847.47 84.27H674.67L721.6 27.73L748.8 194.67ZM1203.2 408.53Q1160.53 408.53 1129.87 390.93Q1099.2 373.33 1083.2 341.07Q1067.2 308.8 1067.2 266.13V94.4H1189.33V248.53Q1189.33 277.87 1204.27 293.87Q1219.2 309.87 1246.4 309.87Q1267.2 309.87 1281.07 301.87Q1294.93 293.87 1302.13 278.4Q1309.33 262.93 1309.33 240.53L1346.13 259.73Q1339.73 308.27 1318.93 341.6Q1298.13 374.93 1268.53 391.73Q1238.93 408.53 1203.2 408.53ZM1329.6 400 1309.33 273.6V94.4H1431.47V292.27L1452.27 400ZM1482.67 -10.67H1604.8V400H1482.67ZM1650.13 -10.67H1772.27V400H1650.13ZM1817.6 88.53 1878.93 101.33 1939.73 88.53V400H1817.6ZM1878.93 68.27Q1848 68.27 1828.8 52.8Q1809.6 37.33 1809.6 11.2Q1809.6 -15.47 1828.8 -30.93Q1848 -46.4 1878.93 -46.4Q1910.93 -46.4 1929.87 -30.93Q1948.8 -15.47 1948.8 11.2Q1948.8 37.33 1929.87 52.8Q1910.93 68.27 1878.93 68.27ZM2170.67 409.07Q2111.47 409.07 2066.67 388.8Q2021.87 368.53 1996.8 332Q1971.73 295.47 1971.73 247.47Q1971.73 198.4 1996.8 161.87Q2021.87 125.33 2066.67 105.33Q2111.47 85.33 2171.2 85.33Q2230.4 85.33 2275.2 105.33Q2320 125.33 2344.8 161.87Q2369.6 198.4 2369.6 247.47Q2369.6 295.47 2344.8 332Q2320 368.53 2275.2 388.8Q2230.4 409.07 2170.67 409.07ZM2171.2 319.47Q2195.2 319.47 2212 310.93Q2228.8 302.4 2237.6 286.13Q2246.4 269.87 2246.4 247.47Q2246.4 224.53 2237.6 208.27Q2228.8 192 2212 183.47Q2195.2 174.93 2171.2 174.93Q2147.2 174.93 2130.13 183.47Q2113.07 192 2104.27 208.27Q2095.47 224.53 2095.47 246.93Q2095.47 269.87 2104.27 286.13Q2113.07 302.4 2130.13 310.93Q2147.2 319.47 2171.2 319.47ZM2387.2 94.4H2509.33L2530.13 220.8V400H2408V202.13ZM2638.93 85.33Q2683.73 85.33 2714.67 102.93Q2745.6 120.53 2762.4 152.8Q2779.2 185.07 2779.2 228.27V400H2656.53V245.87Q2656.53 216 2640.8 200Q2625.07 184 2596.27 184Q2576 184 2561.07 192.53Q2546.13 201.07 2538.13 216.53Q2530.13 232 2530.13 253.87L2493.33 234.67Q2500.27 185.07 2521.33 152Q2542.4 118.93 2572.8 102.13Q2603.2 85.33 2638.93 85.33Z" />
      </svg>
    </div>
  );
}

export function Footer({ rateText, shareHref }: { rateText: string | null; shareHref: string | null }) {
  const giant = useRef<HTMLDivElement>(null);
  const [isCast, setIsCast] = useState(false);

  // The bar drops into the giant logo when it scrolls into view
  useEffect(() => {
    if (!giant.current) return;
    const observer = new IntersectionObserver(([entry]) => setIsCast(entry.isIntersecting), { threshold: 0.35 });
    observer.observe(giant.current);
    return () => observer.disconnect();
  }, []);

  return (
    <footer className="mt-auto overflow-hidden pb-[calc(3.5rem+env(safe-area-inset-bottom))] lg:pb-0">
      <div className="bg-maroon text-ivory">
        <div className={`${wrap} grid gap-x-16 gap-y-12 py-14 lg:grid-cols-[minmax(0,3fr)_minmax(0,1fr)_minmax(0,2fr)] lg:py-20`}>
          <div>
            <p className="max-w-[16ch] text-balance font-display text-3xl font-bold leading-[1.1] tracking-tight sm:text-5xl">Know the rate before you buy.</p>
            {rateText ? <p className="mt-5 text-lg text-gold">22K gold is {rateText} a gram</p> : null}
            {shareHref ? (
              <a href={shareHref} target="_blank" rel="noopener noreferrer" className="mt-6 inline-flex min-h-12 items-center bg-gold px-5 font-semibold text-maroon hover:bg-ivory focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold">
                Send it on WhatsApp
              </a>
            ) : null}
          </div>
          <nav aria-label="Footer">
            <h2 className="font-display text-base font-bold text-gold">On this page</h2>
            <ul className="mt-3 grid grid-cols-2 lg:grid-cols-1">
              {SECTIONS.map(({ id, title }) => (
                <li key={id}><a href={`#${id}`} className={`inline-block py-1.5 ${link}`}>{title}</a></li>
              ))}
            </ul>
          </nav>
          <div>
            <h2 className="font-display text-base font-bold text-gold">About these rates</h2>
            <p className="mt-3 max-w-[52ch] text-ivory/85">
              The Chennai jewellers&rsquo; association (MJDTA) sets the 22K and silver rates. Market prices come from data suppliers.
              The estimate is an experiment. Check with your jeweller before you buy or sell.
            </p>
          </div>
        </div>
      </div>
      <div ref={giant} className="bg-gold pt-8 lg:pt-12">
        <div className={wrap}><GiantLogo isCast={isCast} /></div>
      </div>
      {/* For bots that ignore robots.txt: opening this blocks them for an hour. Hidden from people and screen readers. */}
      <a href={TRAP_LINK} rel="nofollow" tabIndex={-1} aria-hidden="true" className="hidden">Export</a>
    </footer>
  );
}
