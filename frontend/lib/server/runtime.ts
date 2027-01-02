/*
 * What the host provides. On Cloudflare, worker/index.ts puts the Worker's settings and storage here before anything
 * else runs. On a computer they come from process.env and nothing is stored between starts.
 */

/** The part of Cloudflare KV this site uses. */
export interface Store {
  get(key: string, options: { type: "json"; cacheTtl: number }): Promise<unknown>;
  put(key: string, value: string, options?: { expirationTtl: number }): Promise<void>;
}

export interface Limiter {
  limit(options: { key: string }): Promise<{ success: boolean }>;
}

export interface Host {
  RATES?: Store;
  API_LIMIT?: Limiter;
  PAGE_LIMIT?: Limiter;
  [name: string]: unknown;
}

const shared = globalThis as { vmdHost?: Host };

export function setHost(host: Host): void {
  shared.vmdHost = host;
}

export const host = (): Host => shared.vmdHost ?? {};

/** A setting or secret by name, or undefined when it is not set. */
export function setting(name: string): string | undefined {
  const own = shared.vmdHost?.[name];
  return (typeof own === "string" ? own : undefined) || process.env[name] || undefined;
}
