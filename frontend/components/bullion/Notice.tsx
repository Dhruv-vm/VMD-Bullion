import React from "react";
import { Connection } from "./Connection";
import { LogoOnDark } from "./LogoOnDark";

/** The logo with its gold bar knocked out of the mould: something isn't where it should be. */
function MissedCast() {
  return (
    <svg viewBox="-10 -80 850 490" className="w-full" aria-hidden="true">
      <path fill="var(--color-ivory)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path className="bar-missed" fill="var(--color-gold)" d="M90 0H310L226 250H174Z" />
    </svg>
  );
}

/** The gold bar waiting above its mould. */
function WaitingCast() {
  return (
    <svg viewBox="-10 -170 500 580" className="w-full" aria-hidden="true">
      <path fill="var(--color-ivory)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path className="bar-waiting" fill="var(--color-gold)" d="M90 0H310L226 250H174Z" />
    </svg>
  );
}

interface NoticeProps {
  title: string;
  text: string;
  /** Said after "Your internet is working." Left out where the page already knows. */
  whenOnline?: string;
  picture?: React.ReactNode;
  children?: React.ReactNode;
}

/** A whole page for a wrong address or an error, saying whether the visitor's internet is the trouble. */
export function Notice({ title, text, whenOnline, picture = <MissedCast />, children }: NoticeProps) {
  return (
    <main className="flex min-h-dvh flex-col overflow-hidden bg-maroon bar-pattern text-ivory">
      <div className="mx-auto w-full max-w-7xl px-4 pt-8 sm:px-8 lg:px-12 lg:pt-9">
        <LogoOnDark className="h-8 w-auto lg:h-9" />
      </div>
      <div className="mx-auto grid w-full max-w-7xl flex-1 items-center gap-x-16 gap-y-10 px-4 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:px-12">
        <div className="max-lg:order-2">
          <h1 className="max-w-[14ch] text-balance font-display text-4xl font-bold leading-[1.08] tracking-tight sm:text-6xl">{title}</h1>
          <p className="mt-5 max-w-[42ch] text-lg text-ivory/85">{text}</p>
          {whenOnline ? <div className="mt-8 border-t border-gold/40 pt-6"><Connection whenOnline={whenOnline} /></div> : null}
          {children}
        </div>
        <div className="mx-auto w-full max-w-72 sm:max-w-md lg:max-w-xl">{picture}</div>
      </div>
    </main>
  );
}

export const noticeButton = "mt-8 inline-flex min-h-12 items-center bg-gold px-6 font-semibold text-maroon hover:bg-ivory focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold";

/** Takes the place of the whole page while the device has no internet, so no old rate is left on the screen. The same words are in public/offline.html. */
export function Offline() {
  return (
    <div role="alert">
      <Notice
        title="You’re offline"
        text="Rates change through the day, so we don’t show old ones. Check your Wi-Fi or mobile data. The rates open by themselves when you’re back."
        picture={<WaitingCast />}
      />
    </div>
  );
}
