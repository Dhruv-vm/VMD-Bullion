"use client";

import { Notice, noticeButton } from "../components/bullion/Notice";

export default function PageError() {
  return (
    <Notice title="The rates didn’t load" text="Something went wrong while opening the page." whenOnline="The trouble is on our side, and trying again usually fixes it.">
      <button type="button" onClick={() => window.location.reload()} className={noticeButton}>Try again</button>
    </Notice>
  );
}
