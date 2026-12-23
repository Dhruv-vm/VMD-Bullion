"use client";

import React, { useEffect, useState } from "react";
import { apiUrl } from "../../lib/api";
import { NewsStory, dayAndTime, headline, newsLean, newsSides, parseTime } from "../../lib/rate-board";
import { band } from "./SidePanel";

interface NewsSignal {
  total_fresh_scanned: number;
  representative_articles: NewsStory[];
  last_collected_at: string | null;
}

const REFRESH_MS = 10 * 60_000;
const SHOWN_AT_FIRST = 5;

const chip = { BULLISH: "bg-[#1E7A34]", BEARISH: "bg-[#C9281C]" } as const;

/** Headlines from the last 24 hours that could move gold, so the list is new every day. */
export function NewsPanel() {
  const [data, setData] = useState<{ signal: NewsSignal; loadedAt: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        const res = await fetch(apiUrl("/api/news/live-signal?window_hours=24"), { cache: "no-store", signal: controller.signal });
        if (!res.ok) throw new Error(String(res.status));
        setData({ signal: (await res.json()) as NewsSignal, loadedAt: Date.now() });
        setFailed(false);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    };
    void load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const sides = newsSides(data?.signal.representative_articles ?? []);
  const isEmpty = sides.every((s) => s.stories.length === 0);
  const hasMore = sides.some((s) => s.stories.length > SHOWN_AT_FIRST);
  const collected = parseTime(data?.signal.last_collected_at);

  return (
    <section className="mt-6 border border-[#CFC8B8] bg-[#F7F5F0]">
      <h2 className={`px-4 py-2 text-base font-bold sm:px-5 ${band}`}>Today&rsquo;s news that could move gold</h2>
      <div className="p-4 sm:p-5">
        {!data ? (
          <p className="text-sm text-[#5A5548]" role="status">{failed ? "The news could not be loaded. Trying again by itself." : "Loading news…"}</p>
        ) : isEmpty ? (
          <p className="text-sm">No story in the last 24 hours points clearly up or down.</p>
        ) : (
          <>
            <p className="mb-4 text-lg font-semibold">{newsLean(sides)}</p>
            <div className="grid gap-x-12 gap-y-6 lg:grid-cols-2">
              {sides.map(({ key, title, stories }) => (
                <div key={key}>
                  <h3 className="flex items-center gap-2 font-bold">
                    <span className={`inline-flex h-6 min-w-6 items-center justify-center px-1.5 text-sm tabular-nums text-white ${chip[key]}`}>{stories.length}</span>
                    {title}
                  </h3>
                  {stories.length === 0 ? <p className="mt-3 text-sm text-[#5A5548]">None in the last 24 hours.</p> : null}
                  <ul className="mt-2">
                    {stories.slice(0, showAll ? undefined : SHOWN_AT_FIRST).map((story) => (
                      <li key={story.url} className="border-t border-[#DDD7C9] py-2.5 first:border-t-0">
                        <a
                          href={story.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="font-medium underline decoration-[#A08A4C] underline-offset-4 hover:decoration-[#1B1812] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7A5C14]"
                        >
                          {headline(story)}
                        </a>
                        <p className="mt-1 text-sm text-[#5A5548]">
                          {story.source}, {dayAndTime(parseTime(story.published_at), data.loadedAt)}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </>
        )}
        {hasMore ? (
          <button
            onClick={() => setShowAll((all) => !all)}
            aria-expanded={showAll}
            className="mt-4 border border-[#1B1812] px-3 py-1.5 text-sm font-semibold hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#7A5C14]"
          >
            {showAll ? "Show fewer" : "Show all"}
          </button>
        ) : null}
        {data ? (
          <p className="mt-4 max-w-[75ch] text-sm text-[#5A5548]">
            Sorted by key phrases in the headline, so some will be on the wrong side. Checked {data.signal.total_fresh_scanned} headlines
            {collected ? `, last collected ${dayAndTime(collected, data.loadedAt)}` : ""}.
          </p>
        ) : null}
      </div>
    </section>
  );
}
