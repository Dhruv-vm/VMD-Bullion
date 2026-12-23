"use client";

import React, { useEffect, useState } from "react";

type State = "checking" | "online" | "offline" | "unreachable";

/** Asks this site for a small file, because a phone can be on Wi-Fi that has no internet behind it. */
async function check(): Promise<State> {
  if (!navigator.onLine) return "offline";
  try {
    const res = await fetch("/icon.svg", { method: "HEAD", cache: "no-store", signal: AbortSignal.timeout(8_000) });
    return res.ok ? "online" : "unreachable";
  } catch {
    return "offline";
  }
}

const DOTS: Record<State, string> = { checking: "bg-ivory/50", online: "bg-gold", offline: "border-2 border-gold", unreachable: "border-2 border-gold" };

/** Tells the visitor whether the trouble is their internet, and keeps checking. */
export function Connection({ whenOnline }: { whenOnline: string }) {
  const [state, setState] = useState<State>("checking");
  useEffect(() => {
    let isOpen = true;
    const run = () => void check().then((found) => isOpen && setState(found));
    run();
    const timer = setInterval(run, 15_000);
    window.addEventListener("online", run);
    window.addEventListener("offline", run);
    return () => {
      isOpen = false;
      clearInterval(timer);
      window.removeEventListener("online", run);
      window.removeEventListener("offline", run);
    };
  }, []);
  const text: Record<State, string> = {
    checking: "Checking your internet…",
    online: `Your internet is working. ${whenOnline}`,
    offline: "You’re offline. Check your Wi-Fi or mobile data.",
    unreachable: "Your internet is working, but our site isn’t answering properly. Try again in a few minutes.",
  };
  return (
    <p role="status" className="flex items-baseline gap-3 text-lg text-ivory/90">
      <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOTS[state]}`} aria-hidden="true" />
      {text[state]}
    </p>
  );
}
