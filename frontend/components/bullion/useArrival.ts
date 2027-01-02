import { type RefObject, useEffect, useRef, useState } from "react";

/**
 * For something that moves once, the first time it is seen. It is "waiting" only while it is still off the screen, so without
 * scripts, or when the page opens right on it, it simply stands there finished.
 */
export function useArrival<T extends Element>(): [RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [isWaiting, setWaiting] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (!element || !("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let first = true;
    const watch = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setWaiting(false);
        watch.disconnect();
      } else if (first) setWaiting(true);
      first = false;
    }, { threshold: 0.35 });
    watch.observe(element);
    return () => watch.disconnect();
  }, []);
  return [ref, isWaiting];
}
