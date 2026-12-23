import Image from "next/image";
import React from "react";
import { Connection } from "./Connection";

/** The logo with its gold bar knocked out of the mould: something isn't where it should be. */
function MissedCast() {
  return (
    <svg viewBox="-10 -80 850 490" className="w-full" aria-hidden="true">
      <path fill="var(--color-ivory)" d="M0 0H74.18L163.22 265H236.78L324.17 4.94A200 200 0 0 1 306 398.3V237.57L251.42 400H148.58L94 237.57V400H0Z" />
      <path className="bar-missed" fill="var(--color-gold)" d="M90 0H310L226 250H174Z" />
    </svg>
  );
}

interface NoticeProps {
  title: string;
  text: string;
  /** Said after "Your internet is working." */
  whenOnline: string;
  children: React.ReactNode;
}

/** A whole page for a wrong address or an error, saying whether the visitor's internet is the trouble. */
export function Notice({ title, text, whenOnline, children }: NoticeProps) {
  return (
    <main className="flex min-h-dvh flex-col overflow-hidden bg-maroon bar-pattern text-ivory">
      <div className="mx-auto w-full max-w-7xl px-4 pt-8 sm:px-8 lg:px-12 lg:pt-9">
        <Image src="/brand/vmd-logo-one-line-on-dark.svg" alt="VMD Bullion" width={233} height={36} unoptimized style={{ width: "auto" }} className="h-8 lg:h-9" />
      </div>
      <div className="mx-auto grid w-full max-w-7xl flex-1 items-center gap-x-16 gap-y-10 px-4 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:px-12">
        <div className="max-lg:order-2">
          <h1 className="max-w-[12ch] text-balance font-display text-4xl font-bold leading-[1.08] tracking-tight sm:text-6xl">{title}</h1>
          <p className="mt-5 max-w-[42ch] text-lg text-ivory/85">{text}</p>
          <div className="mt-8 border-t border-gold/40 pt-6"><Connection whenOnline={whenOnline} /></div>
          {children}
        </div>
        <div className="mx-auto w-full max-w-72 sm:max-w-md lg:max-w-xl"><MissedCast /></div>
      </div>
    </main>
  );
}

export const noticeButton = "mt-8 inline-flex min-h-12 items-center bg-gold px-6 font-semibold text-maroon hover:bg-ivory focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold";
