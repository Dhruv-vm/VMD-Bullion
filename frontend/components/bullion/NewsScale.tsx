"use client";

import React from "react";
import { useArrival } from "./useArrival";

const MOST_DRAWN = 6;
const REACH = 98;
const LONGEST_TILT = 11;

/** Bars piled up on a pan, three at the bottom. */
function pile(count: number): Array<[number, number]> {
  const rows = count <= 1 ? [1] : count <= 3 ? [2, 1] : [3, 2, 1];
  const width = rows[0] === 3 ? 30 : 42;
  const places = rows.flatMap((n, up) => Array.from({ length: n }, (_, i): [number, number] => [(i - (n - 1) / 2) * width, -up * (width / 2)]));
  return places.slice(0, Math.min(count, MOST_DRAWN));
}

function Pan({ x, y, count }: { x: number; y: number; count: number }) {
  const half = count > 3 ? 13 : 18;
  return (
    <g className="scale-part" style={{ transform: `translate(${x}px, ${y}px)` }}>
      <path d="M0 0L-44 62M0 0L44 62" className="stroke-maroon" strokeWidth="1.6" fill="none" />
      {pile(count).map(([dx, up]) => (
        <g key={`${dx} ${up}`} transform={`translate(${dx} ${62 + up})`}>
          <path d={`M${-half * 0.72} ${-half}H${half * 0.72}L${half} 0H${-half}Z`} fill="url(#piece-gold)" />
          <path d={`M${-half * 0.72} ${-half}H${half * 0.72}L${half * 0.77} ${-half * 0.83}H${-half * 0.77}Z`} fill="#FFE79A" />
        </g>
      ))}
      <path d="M-52 62H52C44 82 -44 82 -52 62Z" className="fill-maroon" />
    </g>
  );
}

/** A gold shop's scale: one bar for each story, and it leans to the side with more. The words beside it say the same. */
export function NewsScale({ up, down }: { up: number; down: number }) {
  const [ref, isWaiting] = useArrival<HTMLDivElement>();
  const lean = up + down === 0 ? 0 : (up - down) / (up + down);
  const tilt = Math.max(-1, Math.min(1, lean * 1.6)) * (isWaiting ? 0 : LONGEST_TILT);
  const angle = (tilt * Math.PI) / 180;
  const dx = Math.cos(angle) * REACH;
  const dy = Math.sin(angle) * REACH;
  return (
    <div ref={ref} className="bg-ivory px-2 pb-4 pt-5">
      <svg viewBox="0 0 342 196" aria-hidden="true" className="mx-auto w-full max-w-sm">
        <path d="M171 22V176" className="stroke-maroon" strokeWidth="7" />
        <path d="M121 190H221L207 174H135Z" className="fill-maroon" />
        <path d={`M${171 - REACH} 35H${171 + REACH}`} style={{ transform: `rotate(${-tilt}deg)`, transformOrigin: "171px 35px" }} className="scale-part stroke-maroon" strokeWidth="7" strokeLinecap="round" />
        <Pan x={171 - dx} y={35 + dy} count={up} />
        <Pan x={171 + dx} y={35 - dy} count={down} />
        <circle cx="171" cy="35" r="11" fill="url(#piece-gold)" className="stroke-maroon" strokeWidth="3" />
      </svg>
      <div className="mx-auto mt-2 grid max-w-sm grid-cols-2 text-center text-maroon">
        <p><b className="font-semibold">Up</b> {up} {up === 1 ? "story" : "stories"}</p>
        <p><b className="font-semibold">Down</b> {down} {down === 1 ? "story" : "stories"}</p>
      </div>
    </div>
  );
}
