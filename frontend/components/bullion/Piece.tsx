import React from "react";

/** The two metals' shine, once for the page. The pieces below use it by name. */
export function PieceMetals() {
  return (
    <svg aria-hidden="true" className="absolute size-0">
      <defs>
        <linearGradient id="piece-gold" x1=".1" y1="0" x2=".6" y2="1"><stop offset="0" stopColor="#FFE79A" /><stop offset=".4" stopColor="#F4B223" /><stop offset=".85" stopColor="#DB8E10" /><stop offset="1" stopColor="#F7BE3A" /></linearGradient>
        <linearGradient id="piece-silver" x1=".1" y1="0" x2=".6" y2="1"><stop offset="0" stopColor="#FFFFFF" /><stop offset=".45" stopColor="#C9D0DC" /><stop offset="1" stopColor="#8F9AAF" /></linearGradient>
      </defs>
    </svg>
  );
}

const TONES = {
  gold: { fill: "url(#piece-gold)", edge: "#8F5608", rim: "#D8921A", mark: "#B8730E", light: "#FFE79A" },
  silver: { fill: "url(#piece-silver)", edge: "#6B7690", rim: "#A3ADBF", mark: "#7C879D", light: "#FFFFFF" },
};

/** The logo's bar, pressed into the metal. */
const stamp = (y: number, w: number) => `M${-w / 2} ${y - w * 0.57}H${w / 2}L${w * 0.118} ${y + w * 0.57}H${-w * 0.118}Z`;

/** A coin or a bar, `size` wide in a space of 60, so that pieces in a list grow with their weight. */
export function Piece({ metal, shape, size, className }: { metal: keyof typeof TONES; shape: "coin" | "bar"; size: number; className?: string }) {
  const tone = TONES[metal];
  const r = size / 2;
  const h = size * 0.42;
  return (
    <svg aria-hidden="true" viewBox="-30 -30 60 60" className={className}>
      {shape === "coin" ? (
        <>
          <circle cy={r * 0.13} r={r} fill={tone.edge} />
          <circle r={r} fill={tone.rim} />
          <circle r={r * 0.82} fill={tone.fill} />
          <path d={stamp(0, r * 0.72)} fill={tone.mark} />
          <path d={`M${-r * 0.6} ${-r * 0.22}A${r * 0.64} ${r * 0.64} 0 0 1 ${-r * 0.05} ${-r * 0.63}`} fill="none" stroke="#FFF6D6" strokeWidth={r * 0.1} strokeLinecap="round" />
        </>
      ) : (
        <g transform={`translate(0 ${h * 0.2})`}>
          <path d={`M${-size * 0.5} ${h * 0.5}L${-size * 0.38} ${-h * 0.35}H${size * 0.38}L${size * 0.5} ${h * 0.5}V${h * 0.68}H${-size * 0.5}Z`} fill={tone.edge} />
          <path d={`M${-size * 0.38} ${-h * 0.35}H${size * 0.38}L${size * 0.5} ${h * 0.5}H${-size * 0.5}Z`} fill={tone.fill} />
          <path d={`M${-size * 0.38} ${-h * 0.35}H${size * 0.38}L${size * 0.4} ${-h * 0.2}H${-size * 0.4}Z`} fill={tone.light} />
          <path d={stamp(h * 0.13, size * 0.15)} fill={tone.mark} />
        </g>
      )}
    </svg>
  );
}
