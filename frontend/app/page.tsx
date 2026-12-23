"use client";

import React, { useCallback, useEffect, useState } from "react";
import Image from "next/image";
import { BullionDashboardPayload, fetchBullionDashboard, openBullionEventStream } from "../lib/api";
import { BoardRate, applyLiveUpdates, applySnapshot } from "../lib/rate-board";
import { Hero } from "../components/bullion/Hero";
import { GrtPanel } from "../components/bullion/GrtPanel";
import { LiveRateBoard } from "../components/bullion/LiveRateBoard";
import { NewsPanel } from "../components/bullion/NewsPanel";
import { NextRatePanel } from "../components/bullion/NextRatePanel";
import { focusRing, wrap } from "../components/bullion/Section";
import { TodayRates } from "../components/bullion/TodayRates";
import { useDailyRates } from "../components/bullion/useDailyRates";

export default function RatesPage() {
  const [rates, setRates] = useState<BoardRate[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isStreaming, setIsStreaming] = useState(false);
  const [failed, setFailed] = useState(false);
  const { daily, now } = useDailyRates();

  const applyDashboard = useCallback((dash: BullionDashboardPayload) => {
    if (!Array.isArray(dash.city_rates)) return;
    const snapshot = dash.city_rates as BoardRate[];
    setRates((shown) => applySnapshot(shown, snapshot));
    setFailed(false);
    setIsLoading(false);
  }, []);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        applyDashboard(await fetchBullionDashboard("CHENNAI", 1, signal));
      } catch {
        if (signal?.aborted) return;
        setFailed(true);
        setIsLoading(false);
      }
    },
    [applyDashboard]
  );

  useEffect(
    () =>
      openBullionEventStream(
        applyDashboard,
        (status) => setIsStreaming(status.connected),
        (updates) => {
          setFailed(false);
          setRates((shown) => applyLiveUpdates(shown, updates));
        }
      ),
    [applyDashboard]
  );

  // The stream carries every change. This covers the first load and any time the stream is down.
  useEffect(() => {
    const controller = new AbortController();
    const run = async () => load(controller.signal);
    void run();
    const timer = setInterval(run, isStreaming ? 60_000 : 5_000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [isStreaming, load]);

  return (
    <>
      <Hero rates={rates} daily={daily} now={now} isConnected={!failed} isLoading={isLoading} />
      <main>
        {failed ? (
          <div role="alert" className="bg-gold">
            <div className={`${wrap} flex flex-wrap items-center justify-between gap-3 py-3`}>
              <span>The rates server isn&rsquo;t answering, so these prices may be old. Trying again by itself.</span>
              <button type="button" onClick={() => void load()} className={`min-h-11 border-2 border-maroon px-4 font-semibold text-maroon hover:bg-maroon hover:text-ivory ${focusRing}`}>
                Try now
              </button>
            </div>
          </div>
        ) : null}
        {isLoading ? null : (
          <>
            <div className={`${wrap} py-14 lg:py-20`}><TodayRates rates={rates} daily={daily} now={now} /></div>
            <div className={`${wrap} pb-14 lg:pb-20`}><LiveRateBoard rates={rates} aside={<GrtPanel />} /></div>
            <div className="bg-ivory"><div className={`${wrap} py-14 lg:py-20`}><NextRatePanel /></div></div>
            <div className={`${wrap} py-14 lg:py-20`}><NewsPanel /></div>
          </>
        )}
      </main>
      <footer className="mt-auto bg-maroon text-ivory/85">
        <div className={`${wrap} flex items-center gap-5 py-8 text-sm`}>
          <Image src="/brand/vmd-mark-on-dark.svg" alt="" width={48} height={40} unoptimized style={{ width: "auto" }} className="h-10 w-auto shrink-0" />
          <p className="max-w-[80ch]">Rates come from KJPL, the Chennai jewellers&rsquo; association (MJDTA) and GRT Jewellers. Check with your jeweller before you buy or sell.</p>
        </div>
      </footer>
    </>
  );
}
