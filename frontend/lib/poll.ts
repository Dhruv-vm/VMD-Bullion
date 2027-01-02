const RETRY_MS = 5_000;
const LONGEST_RETRY_MS = 120_000;
const GIVE_UP_MS = 20_000;
/** Why a load was cut short when it took too long, to tell it from the page being closed. */
export const TOO_SLOW = "too slow";

interface Options {
  retryMs?: number;
  giveUpMs?: number;
  /** For a page that already holds what `load` would fetch: the first turn is after `everyMs`. */
  startLater?: boolean;
}

/**
 * Runs `load` every `everyMs`, which can be worked out afresh each time. When it fails (returns false or throws) it tries
 * again after a few seconds, then after longer and longer gaps, so that thousands of open pages don't hold a struggling
 * server down. A hidden tab asks nothing, and asks at once when it is looked at again.
 * A phone that sleeps stops the timers and can leave a request hanging for good. So the time a turn is due is written down, and
 * on waking a turn that has passed runs at once, and a load that has taken too long is dropped.
 * Returns the function that stops it.
 */
export function poll(load: (signal: AbortSignal) => Promise<boolean>, everyMs: number | (() => number), { retryMs = RETRY_MS, giveUpMs = GIVE_UP_MS, startLater = false }: Options = {}): () => void {
  const page = typeof document === "undefined" ? null : document;
  const view = typeof window === "undefined" ? null : window;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let attempt: { controller: AbortController; since: number } | null = null;
  let dueAt = 0;
  let failures = 0;
  let isStopped = false;
  const next = () => {
    const wait = typeof everyMs === "function" ? everyMs() : everyMs;
    // Up to a fifth longer, so pages opened at the same moment drift apart
    const spread = 1 + Math.random() / 5;
    const ms = (failures === 0 ? wait : Math.min(retryMs * 2 ** (failures - 1), LONGEST_RETRY_MS)) * spread;
    dueAt = Date.now() + ms;
    clearTimeout(timer);
    timer = setTimeout(run, ms);
  };
  const run = async () => {
    if (page?.hidden || attempt || isStopped) return;
    clearTimeout(timer);
    const controller = new AbortController();
    const mine = { controller, since: Date.now() };
    attempt = mine;
    const limit = setTimeout(() => controller.abort(TOO_SLOW), giveUpMs);
    const cut = new Promise<boolean>((done) => controller.signal.addEventListener("abort", () => done(false)));
    let ok = false;
    try {
      ok = await Promise.race([load(controller.signal), cut]);
    } catch {
      // Same as a failed load: tried again below
    }
    clearTimeout(limit);
    attempt = null;
    failures = ok ? 0 : failures + 1;
    if (!isStopped) next();
  };
  const wake = () => {
    if (page?.hidden || isStopped) return;
    if (attempt) {
      if (Date.now() - attempt.since > giveUpMs) attempt.controller.abort(TOO_SLOW);
    } else if (Date.now() >= dueAt) void run();
  };
  page?.addEventListener("visibilitychange", wake);
  view?.addEventListener("pageshow", wake);
  view?.addEventListener("focus", wake);
  if (startLater) next();
  else void run();
  return () => {
    isStopped = true;
    attempt?.controller.abort();
    clearTimeout(timer);
    page?.removeEventListener("visibilitychange", wake);
    view?.removeEventListener("pageshow", wake);
    view?.removeEventListener("focus", wake);
  };
}
