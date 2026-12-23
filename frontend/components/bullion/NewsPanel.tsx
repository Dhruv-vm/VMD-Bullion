"use client";

import React, { useState } from "react";
import { dayAndTime, headline, newsLean, newsSides, parseTime } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { SectionTitle, focusRing } from "./Section";

const SHOWN_AT_FIRST = 4;

/** Headlines from the last 24 hours that could move gold, so the list is new every day. */
export function NewsPanel({ news, now }: { news: SiteData["news"]; now: number }) {
  const [showAll, setShowAll] = useState(false);
  const sides = newsSides(news?.stories ?? []);
  const isEmpty = sides.every((s) => s.stories.length === 0);
  const hasMore = sides.some((s) => s.stories.length > SHOWN_AT_FIRST);
  const collected = parseTime(news?.collectedAt);

  return (
    <section aria-labelledby="news-title">
      <SectionTitle id="news-title" note={news && !isEmpty ? newsLean(sides) : undefined}>Today&rsquo;s news that could move gold</SectionTitle>
      {!news ? (
        <p className="text-muted" role="status">The news isn&rsquo;t ready yet. Trying again by itself.</p>
      ) : isEmpty ? (
        <p>No story in the last 24 hours points clearly up or down.</p>
      ) : (
        <div className="grid gap-x-16 gap-y-10 lg:grid-cols-2">
          {sides.map(({ key, title, stories }) => (
            <div key={key}>
              <h3 className="flex items-baseline justify-between gap-3 border-b-2 border-maroon pb-2 font-display text-base font-bold tracking-tight text-maroon">
                {title}
                <span className="tabular-nums">{stories.length}</span>
              </h3>
              {stories.length === 0 ? <p className="mt-3 text-muted">None in the last 24 hours.</p> : null}
              <ul>
                {stories.slice(0, showAll ? undefined : SHOWN_AT_FIRST).map((story) => (
                  <li key={story.url} className="border-t border-line py-4 first:border-t-0">
                    <a
                      href={story.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={`text-lg font-medium leading-snug decoration-gold decoration-2 underline-offset-4 hover:underline ${focusRing}`}
                    >
                      {headline(story)}
                    </a>
                    <p className="mt-1 text-sm text-muted">
                      {story.source}, {dayAndTime(parseTime(story.published_at), now)}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      {hasMore ? (
        <button
          type="button"
          onClick={() => setShowAll((all) => !all)}
          aria-expanded={showAll}
          className={`mt-6 min-h-11 bg-maroon px-5 font-semibold text-ivory hover:bg-maroon-deep ${focusRing}`}
        >
          {showAll ? "Show fewer" : "Show all"}
        </button>
      ) : null}
      {news ? (
        <p className="mt-6 max-w-[75ch] text-sm text-muted">
          Sorted by key phrases in the headline, so some will be on the wrong side. Checked {news.scanned} headlines
          {collected ? `, last collected ${dayAndTime(collected, now)}` : ""}.
        </p>
      ) : null}
    </section>
  );
}
