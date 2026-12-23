"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BullionDashboardPayload, fetchBullionDashboard, openBullionEventStream } from "../lib/api";
import { BoardRate, applyLiveUpdates, applySnapshot } from "../lib/rate-board";
import { GrtPanel } from "../components/bullion/GrtPanel";
import { LiveRateBoard } from "../components/bullion/LiveRateBoard";
import { NewsPanel } from "../components/bullion/NewsPanel";
import { NextRatePanel } from "../components/bullion/NextRatePanel";
import { TodayRates } from "../components/bullion/TodayRates";

export default function RatesPage() {
  const [rates, setRates] = useState<BoardRate[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isStreaming, setIsStreaming] = useState(false);
  const [failed, setFailed] = useState(false);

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
    <div className="mx-auto w-full max-w-[90rem] sm:p-5">
      <main className="bg-white p-3 sm:p-6">
        {isLoading ? (
          <p className="py-24 text-center text-lg" role="status">Loading rates…</p>
        ) : (
          <>
            {failed ? (
              <div role="alert" className="mb-5 flex flex-wrap items-center justify-between gap-3 border border-[#C9281C] bg-[#FDF1EF] px-4 py-3">
                <span>The rates server isn&rsquo;t answering, so these prices may be old. Trying again by itself.</span>
                <button
                  onClick={() => void load()}
                  className="border border-[#1B1812] px-3 py-1.5 font-semibold hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7A5C14]"
                >
                  Try now
                </button>
              </div>
            ) : null}
            <LiveRateBoard rates={rates} isConnected={!failed} aside={<GrtPanel />}>
              <TodayRates rates={rates} />
            </LiveRateBoard>
            <NextRatePanel />
            <NewsPanel />
          </>
        )}
      </main>
    </div>
  );
}
