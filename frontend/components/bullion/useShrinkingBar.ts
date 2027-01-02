import { useEffect, useRef } from "react";

/** The bar once it is small, below the phone's own status bar. */
const SMALL = 56;
const SMALL_TEXT = 26;
/** The narrowest folding phones, closed. */
const TINY = { width: 300, text: 22 };

/**
 * On a phone the gold bar stays at the top while the page scrolls, and gets shorter by exactly as much as was scrolled, so the
 * page never slides under it, until it is a slim bar with only the rate. It is the same bar all the way: at the very top it is an
 * ordinary part of the page, and from the first pixel it is held in place while its holder keeps the space it had.
 * Only numbers are set here. What they do to the logo, the words and the shape is in globals.css, under .shrinking.
 */
export function useShrinkingBar() {
  const holder = useRef<HTMLDivElement>(null);
  const price = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    const space = holder.current;
    const bar = space?.firstElementChild as HTMLElement | null;
    if (!space || !bar) return;
    const wide = matchMedia("(min-width: 64rem)");
    let size: { full: number; small: number; priceAt: number } | null = null;
    let width = innerWidth;
    let frame = 0;

    const release = () => {
      size = null;
      bar.classList.remove("shrinking", "is-small");
      space.style.height = "";
    };
    const draw = () => {
      frame = 0;
      const y = scrollY;
      if (wide.matches || y <= 0 || !price.current) return size ? release() : undefined;
      if (!size) {
        const gold = bar.firstElementChild as HTMLElement;
        const top = bar.getBoundingClientRect().top;
        const text = price.current.getBoundingClientRect();
        const statusBar = parseFloat(getComputedStyle(gold).paddingTop) - 28;
        size = { full: gold.offsetHeight, small: SMALL + statusBar, priceAt: text.top - top + text.height / 2 };
        space.style.height = `${bar.offsetHeight}px`;
        bar.style.setProperty("--full", `${size.full}px`);
        bar.style.setProperty("--price-move", `${statusBar + SMALL / 2 - 1 - size.priceAt}px`);
        bar.style.setProperty("--price-scale", String((innerWidth < TINY.width ? TINY.text : SMALL_TEXT) / parseFloat(getComputedStyle(price.current).fontSize)));
        bar.style.setProperty("--status", `${statusBar}px`);
        bar.classList.add("shrinking");
      }
      const height = Math.max(size.small, size.full - y);
      const done = (size.full - height) / (size.full - size.small);
      bar.style.setProperty("--height", `${height}px`);
      bar.style.setProperty("--done", done.toFixed(4));
      bar.classList.toggle("is-small", done > 0.9);
    };
    const ask = () => { frame ||= requestAnimationFrame(draw); };
    const resized = () => {
      if (innerWidth === width) return ask(); // Only the browser's address bar came or went
      width = innerWidth;
      release();
      ask();
    };
    draw();
    addEventListener("scroll", ask, { passive: true });
    addEventListener("resize", resized);
    return () => {
      cancelAnimationFrame(frame);
      removeEventListener("scroll", ask);
      removeEventListener("resize", resized);
      release();
    };
  }, []);
  return { holder, price };
}
