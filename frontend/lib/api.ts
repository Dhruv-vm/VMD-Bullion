/**
 * Centralized API routing helper for VMD Bullion Frontend.
 * Supports explicit cross-origin Oracle backend via NEXT_PUBLIC_API_BASE_URL (Vercel deployment)
 * or Next.js rewrite proxy (/api/*) in local development.
 */

import type { LiveUpdate } from "./rate-board";

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  return raw.replace(/\/+$/, "");
}

export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const base = getApiBaseUrl();
  return base ? `${base}${normalizedPath}` : normalizedPath;
}

export type BullionDashboardPayload = Record<string, unknown>;

export async function fetchBullionDashboard(
  city: string = "CHENNAI",
  historyLimit: number = 30,
  signal?: AbortSignal
): Promise<BullionDashboardPayload> {
  const res = await fetch(
    apiUrl(`/api/bullion/dashboard?city=${encodeURIComponent(city)}&history_limit=${historyLimit}`),
    { cache: "no-store", signal }
  );
  if (!res.ok) {
    throw new Error(`Dashboard request failed with HTTP ${res.status}`);
  }
  return res.json();
}

export function openBullionEventStream(
  onSnapshot: (data: BullionDashboardPayload) => void,
  onStatus: (status: { connected: boolean; degraded?: boolean; message?: string }) => void,
  onLiveRates?: (updates: LiveUpdate[]) => void
): () => void {
  if (typeof window === "undefined" || typeof EventSource === "undefined") {
    return () => {};
  }

  let closed = false;
  let es: EventSource | null = null;
  let watchdogTimer: ReturnType<typeof setInterval> | null = null;
  let lastActivity = Date.now();

  const connect = () => {
    if (closed) return;
    if (es) {
      try {
        es.close();
      } catch {
        // ignore
      }
    }

    try {
      es = new EventSource(apiUrl("/api/bullion/stream"));
      lastActivity = Date.now();

      es.addEventListener("snapshot", (ev: MessageEvent) => {
        if (closed) return;
        lastActivity = Date.now();
        try {
          const parsed = JSON.parse(ev.data);
          onSnapshot(parsed);
          onStatus({ connected: true, degraded: false });
        } catch {
          // Ignore malformed frame
        }
      });

      es.addEventListener("live_rates", (ev: MessageEvent) => {
        if (closed) return;
        lastActivity = Date.now();
        try {
          onLiveRates?.(JSON.parse(ev.data) as LiveUpdate[]);
        } catch {
          // Ignore malformed frame
        }
      });

      es.addEventListener("heartbeat", () => {
        if (!closed) {
          lastActivity = Date.now();
          onStatus({ connected: true, degraded: false });
        }
      });

      es.addEventListener("status", (ev: MessageEvent) => {
        if (closed) return;
        lastActivity = Date.now();
        try {
          const parsed = JSON.parse(ev.data);
          onStatus({ connected: true, degraded: parsed.status === "DEGRADED", message: parsed.error });
        } catch {
          onStatus({ connected: true, degraded: true });
        }
      });

      es.onerror = () => {
        if (!closed) {
          onStatus({ connected: false, degraded: true, message: "SSE reconnecting..." });
        }
      };
    } catch {
      if (!closed) {
        onStatus({ connected: false, degraded: true, message: "Failed to open EventSource" });
      }
    }
  };

  connect();

  // Watchdog timer: If no events received for >35s (2 missed heartbeats), force reconnect
  watchdogTimer = setInterval(() => {
    if (closed) return;
    if (Date.now() - lastActivity > 35000) {
      onStatus({ connected: false, degraded: true, message: "SSE heartbeat timeout, reconnecting..." });
      connect();
    }
  }, 10000);

  return () => {
    closed = true;
    if (watchdogTimer) clearInterval(watchdogTimer);
    if (es) {
      try {
        es.close();
      } catch {
        // ignore
      }
    }
  };
}
