interface Entry {
  value?: unknown;
  at: number;
  pending?: Promise<unknown>;
}

// On globalThis, so the warm-up at start and every page share one copy
const store: Map<string, Entry> = ((globalThis as { vmdCache?: Map<string, Entry> }).vmdCache ??= new Map());

/**
 * One copy of each answer for all visitors, so a thousand open pages ask the backend no more often than one.
 * - younger than `freshMs`: the copy is used
 * - younger than `usableMs`: the copy is used, and a newer one is fetched behind it
 * - older, or none: waits for a new one, and falls back to the old copy if that fails
 */
export async function cached<T>(key: string, freshMs: number, usableMs: number, load: () => Promise<T>): Promise<{ value: T; at: number }> {
  let entry = store.get(key);
  if (!entry) store.set(key, (entry = { at: 0 }));
  const current = entry;
  const age = Date.now() - current.at;
  if (current.value === undefined || age >= freshMs) {
    current.pending ??= load()
      .then((value) => {
        current.value = value;
        current.at = Date.now();
      })
      .finally(() => {
        current.pending = undefined;
      });
    if (current.value === undefined || age >= usableMs) {
      try {
        await current.pending;
      } catch (error) {
        if (current.value === undefined) throw error;
      }
    } else {
      current.pending.catch(() => {});
    }
  }
  return { value: current.value as T, at: current.at };
}
