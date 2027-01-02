interface Entry {
  value?: unknown;
  at: number;
  loadingSince: number;
}

const store: Map<string, Entry> = ((globalThis as { vmdCache?: Map<string, Entry> }).vmdCache ??= new Map());
const LOADING_MS = 10_000;

/** Puts in an answer that was just made, so the next question does not get the one before it. */
export function remember(key: string, value: unknown): void {
  store.set(key, { value, at: Date.now(), loadingSince: 0 });
}

/**
 * One copy of each answer for all visitors, so a thousand open pages ask the source no more often than one.
 * Once the copy is older than `freshMs` one visitor's request fetches a new one; the others meanwhile get the old copy, and
 * so does everyone if the fetch fails. Promises are never shared: Cloudflare does not let one request wait for another's.
 */
export async function cached<T>(key: string, freshMs: number, load: () => Promise<T>): Promise<{ value: T; at: number }> {
  let entry = store.get(key);
  if (!entry) store.set(key, (entry = { at: 0, loadingSince: 0 }));
  const now = Date.now();
  const has = entry.value !== undefined;
  if (has && (now - entry.at < freshMs || now - entry.loadingSince < LOADING_MS)) return { value: entry.value as T, at: entry.at };
  entry.loadingSince = now;
  try {
    entry.value = await load();
    entry.at = Date.now();
  } catch (error) {
    if (entry.value === undefined) throw error;
  } finally {
    entry.loadingSince = 0;
  }
  return { value: entry.value as T, at: entry.at };
}
