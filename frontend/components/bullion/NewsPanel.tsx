"use client";

import React, { useState } from "react";
import { type Metal, type NewsStory, dayAndTime, headline, newsHeading, newsLean, newsSides, parseTime, silverStories } from "../../lib/rate-board";
import type { SiteData } from "../../lib/site";
import { NewsScale } from "./NewsScale";
import { SectionTitle, focusRing } from "./Section";

const SHOWN_AT_FIRST = 4;
/** The newest of each side, so both are always seen. */
const FIRST_OF_EACH_SIDE = 2;

function Story({ story, now, side }: { story: NewsStory; now: number; side?: "BULLISH" | "BEARISH" }) {
  return (
    <li className={`border-t border-line py-4 first:border-t-0 ${side ? "grid grid-cols-[2.25rem_1fr] gap-x-3.5" : ""}`}>
      {side ? (
        <span className={`row-span-2 grid size-9 place-items-center ${side === "BULLISH" ? "bg-true-gold text-maroon" : "bg-maroon text-ivory"}`}>
          <svg viewBox="0 0 10 8" className={`h-3 w-4 ${side === "BULLISH" ? "" : "rotate-180"}`} fill="currentColor" aria-hidden="true"><path d="M5 0 10 8H0z" /></svg>
          <span className="sr-only">{side === "BULLISH" ? "Could push gold up" : "Could push gold down"}</span>
        </span>
      ) : null}
      <a
        href={story.url}
        target="_blank"
        rel="noopener noreferrer"
        className={`text-lg font-medium leading-snug decoration-focus decoration-2 underline-offset-4 hover:underline ${focusRing}`}
      >
        {headline(story)}
      </a>
      <p className="mt-1 text-sm text-muted">
        {story.source}, {dayAndTime(parseTime(story.published_at), now)}
      </p>
    </li>
  );
}

/** Headlines about silver from the last 24 hours, or those that could move gold, so the list is new every day. */
export function NewsPanel({ metal, news, now }: { metal: Metal; news: SiteData["news"]; now: number }) {
  const [showAll, setShowAll] = useState(false);
  const sides = newsSides(news?.stories ?? []);
  const silver = silverStories(news?.silver ?? []);
  const isSilver = metal === "silver";
  const isEmpty = isSilver ? silver.length === 0 : sides.every((s) => s.stories.length === 0);
  const hasMore = isSilver ? silver.length > SHOWN_AT_FIRST : sides.some((s) => s.stories.length > FIRST_OF_EACH_SIDE);

  return (
    <section aria-labelledby="news-title" className="panel">
      <SectionTitle id="news-title" note={news && !isEmpty && !isSilver ? newsLean(sides) : undefined}>{isSilver ? "Today’s silver news" : isEmpty ? "Today’s news that could move gold" : newsHeading(sides)}</SectionTitle>
      {!news ? (
        <p className="text-muted" role="status">The news isn&rsquo;t ready yet. Trying again by itself.</p>
      ) : isEmpty ? (
        <p>{isSilver ? "No story about silver in the last 24 hours." : "No story in the last 24 hours points clearly up or down."}</p>
      ) : isSilver ? (
        <ul className="grid gap-x-16 border-t-2 border-maroon lg:grid-cols-2 lg:[&>li:nth-child(2)]:border-t-0">
          {silver.slice(0, showAll ? undefined : SHOWN_AT_FIRST).map((story) => <Story key={story.url} story={story} now={now} />)}
        </ul>
      ) : (
        <div className="grid items-start gap-x-16 gap-y-4 lg:grid-cols-[24rem_1fr]">
          <NewsScale up={sides[0].stories.length} down={sides[1].stories.length} />
          <ul>
            {sides.flatMap(({ key, stories }) => stories.slice(0, showAll ? undefined : FIRST_OF_EACH_SIDE).map((story) => <Story key={story.url} story={story} now={now} side={key} />))}
          </ul>
        </div>
      )}
      {hasMore ? (
        <button
          type="button"
          onClick={() => setShowAll((all) => !all)}
          aria-expanded={showAll}
          className={`mt-6 min-h-11 bg-maroon px-5 font-semibold text-ivory hover:bg-maroon-deep ${focusRing}`}
        >
          {showAll ? "Show fewer" : `See all ${isSilver ? silver.length : sides[0].stories.length + sides[1].stories.length} stories`}
        </button>
      ) : null}
      {news && !isEmpty && !isSilver ? <p className="mt-6 text-sm text-muted">Sorted by computer, so a story can be on the wrong side.</p> : null}
    </section>
  );
}
