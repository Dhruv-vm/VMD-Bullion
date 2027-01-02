"use client";

import React, { useEffect, useId, useState } from "react";
import Image from "next/image";
import { type Metal, dayName, jewelleryBill, parseTime, rupees } from "../../lib/rate-board";
import { BigPrice } from "./BigPrice";
import { MetalSwitch } from "./MetalSwitch";
import { SectionTitle, focusRing } from "./Section";
import { useArrival } from "./useArrival";

/** Digits and one dot. Letters, signs and a second dot never get in, typed or pasted. A comma typed for a dot is taken as one. */
const digits = (text: string) => {
  const [whole, ...rest] = text.replace(/,(?=\d{0,2}$)/, ".").replace(/[^\d.]/g, "").split(".");
  return rest.length > 0 ? `${whole}.${rest.join("")}` : whole;
};

const MOST = { weight: 100_000, va: 100 };

/** One tap for the weights and VA people ask for most. Anything else is typed. */
const QUICK = {
  gold: [["1 g", "1"], ["1 sovereign", "8"], ["2 sovereigns", "16"], ["5 sovereigns", "40"]],
  silver: [["10 g", "10"], ["50 g", "50"], ["100 g", "100"], ["1 kg", "1000"]],
  va: [["5%", "5"], ["10%", "10"], ["15%", "15"], ["20%", "20"]],
};

/** A box to type a number in, with the usual ones below it. A tap selects what is there, so that typing replaces it. */
function NumberBox({ label, hint, unit, value, quick, placeholder, onChange }: { label: string; hint: string; unit: string; value: string; quick: string[][]; placeholder?: string; onChange: (text: string) => void }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="text-lg font-semibold">{label}</label>
      <p id={`${id}-hint`} className="text-sm text-muted">{hint}</p>
      <div className="mt-2.5 flex min-h-14 items-center border-2 border-maroon bg-white pr-4 font-display text-2xl font-bold text-maroon focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-maroon">
        <input id={id} aria-describedby={`${id}-hint`} value={value} onFocus={(e) => e.target.select()} onChange={(e) => onChange(digits(e.target.value))} inputMode="decimal" enterKeyHint="done" autoComplete="off" maxLength={9} placeholder={placeholder} className="min-h-14 w-full min-w-0 bg-transparent px-4 tabular-nums placeholder:text-base placeholder:text-muted focus:outline-none" />
        <span>{unit}</span>
      </div>
      <div role="group" aria-label={`Usual ${label}`} className={`mt-2.5 grid gap-2 ${quick.some(([name]) => name.length > 6) ? "grid-cols-2 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4" : "grid-cols-4"}`}>
        {quick.map(([name, amount]) => (
          <button key={amount} type="button" aria-pressed={value === amount} onClick={() => onChange(amount)} className={`min-h-11 whitespace-nowrap border-2 border-maroon px-1 text-sm font-semibold sm:text-base ${focusRing} ${value === amount ? "bg-maroon text-ivory" : "bg-white text-maroon hover:bg-maroon/10"}`}>{name}</button>
        ))}
      </div>
    </div>
  );
}

function Line({ label, detail, amount }: { label: string; detail: string; amount: string }) {
  return (
    <div className="flex items-baseline gap-2 py-2">
      <dt>{label}<span className="block text-sm text-muted">{detail}</span></dt>
      <span aria-hidden="true" className="min-w-4 flex-1 border-b-2 border-dotted border-line" />
      <dd className="font-semibold tabular-nums">{amount}</dd>
    </div>
  );
}

/** A shop's bill before going to the shop: rate x grams, plus the shop's VA, plus GST. */
export function BillCalculator({ metal, onMetal, rate, published, now, gst }: { metal: Metal; onMetal: ((metal: Metal) => void) | null; rate: number; published: string | null | undefined; now: number; gst: number | null }) {
  const [weights, setWeights] = useState({ gold: "8", silver: "100" });
  const weight = weights[metal];
  const setWeight = (typed: string) => setWeights((old) => ({ ...old, [metal]: typed }));
  const [added, setAdded] = useState("");
  const [paper, isWaiting] = useArrival<HTMLDivElement>();
  // On a phone the calculator is folded away until it is asked for: here, or by a link to it from elsewhere on the page
  const [isOpen, setIsOpen] = useState(false);
  useEffect(() => {
    const open = (event?: Event) => {
      if (event?.type === "click" ? (event.target as Element).closest('a[href="#bill"]') : location.hash === "#bill") setIsOpen(true);
    };
    const first = setTimeout(open);
    addEventListener("click", open);
    addEventListener("hashchange", open);
    return () => {
      clearTimeout(first);
      removeEventListener("click", open);
      removeEventListener("hashchange", open);
    };
  }, []);
  const grams = weight.trim() === "" ? NaN : Number(weight);
  const noVa = added.trim() === "";
  const va = noVa ? 0 : Number(added);
  const gstShare = gst ? Math.round((gst / rate - 1) * 10_000) / 10_000 : 0.03;
  const time = parseTime(published);
  const rateDay = time === null ? null : dayName(new Date(time).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }), now).replace(/^(Today|Yesterday)$/, (day) => day.toLowerCase());
  const isWeight = Number.isFinite(grams) && grams > 0 && grams <= MOST.weight;
  const isVa = Number.isFinite(va) && va <= MOST.va;
  const bill = isWeight && isVa ? jewelleryBill(rate, grams, va, gstShare) : null;
  return (
    <section aria-labelledby="bill-title" className="panel">
      <SectionTitle id="bill-title" note={`Know the full price before you go to the shop.`}>Jewellery bill</SectionTitle>
      <button type="button" aria-expanded={isOpen} aria-controls="bill-calculator" onClick={() => setIsOpen((open) => !open)} className={`flex min-h-14 w-full items-center justify-between border-2 border-maroon px-5 text-lg font-semibold lg:hidden ${focusRing} ${isOpen ? "mb-8 bg-white text-maroon" : "bg-maroon text-ivory"}`}>
        {isOpen ? "Close the calculator" : "Open the calculator"}
        <svg aria-hidden="true" viewBox="0 0 12 8" className={`h-2.5 w-4 ${isOpen ? "rotate-180" : ""}`}><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
      </button>
      <div id="bill-calculator" className={isOpen ? "" : "max-lg:hidden"}>
      {onMetal ? <div className="mb-8"><MetalSwitch metal={metal} onChange={onMetal} onLight /></div> : null}
      <div className="grid items-start gap-x-16 gap-y-10 lg:grid-cols-2">
        <div className="space-y-7">
          <NumberBox label="Weight in grams" hint={`Type the net ${metal} weight, such as ${metal === "gold" ? "12.5" : "250"}`} unit="g" quick={QUICK[metal]} value={weight} placeholder="Type the grams" onChange={setWeight} />
          <NumberBox label="VA" hint="The shop’s making and wastage charge. Ask them for it" unit="%" quick={QUICK.va} value={added} placeholder="Type the VA" onChange={setAdded} />
        </div>
        <div ref={paper} aria-live="polite">
          {bill ? (
            <div className={`receipt ${isWaiting ? "receipt-waiting" : ""} mx-auto w-full max-w-sm`}>
              <div className="receipt-paper px-5 pb-9 pt-7 sm:px-7">
                <Image src={`/brand/vmd-logo-one-line-on-${metal === "silver" ? "silver" : "ivory"}.svg`} alt="VMD Bullion" width={148} height={23} unoptimized style={{ width: "auto" }} className="mx-auto h-6" />
                <p className="mt-2 text-center text-sm text-muted">{rateDay ? `Worked out with the rate of ${rateDay}` : "Worked out with the latest rate"}</p>
                <dl className="mt-4 border-y-2 border-dashed border-line py-3 text-lg">
                  <Line label={metal === "gold" ? "Gold" : "Silver"} detail={`${grams} g at ${rupees(rate)}`} amount={rupees(bill.gold)} />
                  <Line label="VA" detail={noVa ? "Not added yet" : `${va}%`} amount={noVa ? "–" : rupees(bill.va)} />
                  <Line label="GST" detail={`${Number((gstShare * 100).toFixed(2))}%`} amount={rupees(bill.gst)} />
                </dl>
                <p className="mt-4 font-semibold">{noVa ? "You pay, before VA" : "You pay"}</p>
                <p className={`font-display font-bold leading-tight tracking-tight text-maroon ${rupees(bill.total).length > 11 ? "text-xl sm:text-2xl" : "text-[2rem] sm:text-4xl"}`}><BigPrice text={rupees(bill.total)} /></p>
                <p className="mt-3 text-sm text-muted">A guide, not a shop&rsquo;s bill.</p>
              </div>
            </div>
          ) : (
            <p className="text-lg font-medium">{isWeight ? "Type a VA from 0 to 100%." : "Type a weight above 0 grams."}</p>
          )}
        </div>
      </div>
      </div>
    </section>
  );
}
