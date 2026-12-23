import type { LiveData, SiteData } from "./site";

/** Reads the website's own API. Once the page's pass has run out, gets a new one and tries again. */
async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const get = () => fetch(path, { cache: "no-store", signal });
  let res = await get();
  if (res.status === 401) {
    await fetch("/api/session", { method: "POST", signal });
    res = await get();
  }
  if (!res.ok) throw new Error(String(res.status));
  return (await res.json()) as T;
}

export const fetchSite = (signal: AbortSignal) => read<SiteData>("/api/site", signal);
export const fetchLive = (signal: AbortSignal) => read<LiveData>("/api/site/live", signal);
