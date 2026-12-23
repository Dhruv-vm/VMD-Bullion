/** The one Cloudflare type worker/index.ts needs, so the rest of Cloudflare's types don't replace the browser's. */
interface ExecutionContext {
  waitUntil(promise: Promise<unknown>): void;
  passThroughOnException(): void;
}
