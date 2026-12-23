"use client";

import React, { useState } from "react";

export interface ShareRate {
  price: string;
  day: string;
  date: string;
}

/**
 * Opens the phone's own share menu, or copies the message where there is none.
 * The link carries the rate's day, so apps that remember a link's picture fetch a new one each day.
 */
export function ShareButton({ share }: { share: ShareRate }) {
  const [note, setNote] = useState("");

  const send = async () => {
    const url = `${window.location.origin}/?d=${share.date}`;
    const text = `22K gold in Chennai, ${share.day}: ${share.price} per gram`;
    if (navigator.share) {
      try {
        await navigator.share({ text, url });
      } catch {
        // Closed without sharing
      }
      return;
    }
    try {
      await navigator.clipboard.writeText(`${text}\n${url}`);
      setNote("Copied. Paste it in any chat.");
    } catch {
      setNote(`Copy this link: ${url}`);
    }
  };

  return (
    <div className="mt-6">
      <button type="button" onClick={send} className="min-h-12 bg-gold px-5 font-semibold text-maroon hover:bg-ivory focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold">
        Share today&rsquo;s rate
      </button>
      <p className="mt-2 min-h-6 break-all text-sm" role="status">{note}</p>
    </div>
  );
}
