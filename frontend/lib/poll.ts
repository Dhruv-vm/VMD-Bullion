const RETRY_MS = 5_000;

/**
 * Runs `load` now and then every `everyMs`, which can be worked out afresh each time. When it fails (returns false or throws) it tries again after a few seconds
 * instead of waiting for the next turn, so a page opened while the server is starting fills in by itself.
 * Returns the function that stops it.
 */
export function poll(load: (signal: AbortSignal) => Promise<boolean>, everyMs: number | (() => number), retryMs = RETRY_MS): () => void {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const run = async () => {
    let ok = false;
    try {
      ok = await load(controller.signal);
    } catch {
      // Same as a failed load: tried again below
    }
    if (controller.signal.aborted) return;
    const wait = typeof everyMs === "function" ? everyMs() : everyMs;
    timer = setTimeout(run, ok ? wait : Math.min(retryMs, wait));
  };
  void run();
  return () => {
    controller.abort();
    clearTimeout(timer);
  };
}
