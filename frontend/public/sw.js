/*
 * What a returning visitor sees while the page is not there yet, from one file kept on the device (offline.html):
 * the loader when the site takes long to answer, "You're offline" when there is no internet, and a page of our own when the
 * site answers with an error, in place of the browser's.
 * Prices are never kept: an old one could pass for new.
 */
const CACHE = "vmd-offline-5";
const FILE = "/offline.html";
/** How long the browser's own blank screen may last before the loader comes */
const PATIENCE_MS = 700;
/** After this, Wi-Fi that has no internet behind it counts as no internet */
const GIVE_UP_MS = 20_000;
/** A page that arrived behind the loader is used only right away, so that no old price is shown */
const FRESH_MS = 20_000;

/** Pages on their way or just arrived behind the loader, by address */
const coming = new Map();
/** The styles of the page behind the loader. Safari would fetch them a second time, and stay blank until they came */
const styles = new Map();

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.add(new Request(FILE, { cache: "reload" }))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name)))).then(() => self.clients.claim())
  );
});

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const addressOf = (url) => url.split("#")[0];

/** Which of the pages in the file: "loading", "trouble", "busy" or, without a name, "You're offline". */
async function ownPage(name) {
  const file = await caches.match(FILE);
  if (!file) return null;
  if (!name) return file;
  const html = (await file.text()).replace('<html lang="en">', `<html lang="en" class="${name}">`);
  return new Response(html, { headers: file.headers });
}

/** An error of the site or of Cloudflare becomes a page of ours. "Page not found" has its own already. */
async function presentable(response) {
  if (response.status < 500 && response.status !== 429) return response;
  return (await ownPage(response.status === 429 ? "busy" : "trouble")) ?? response;
}

/** The whole page, with its styles already on the device, so that it replaces the loader in one go. */
async function complete(response) {
  if (response.type === "opaqueredirect") return response;
  const html = await response.text();
  const names = [...new Set(html.match(/\/_next\/static\/[\w./~-]+\.css/g) || [])];
  styles.clear();
  await Promise.all(names.map(async (name) => {
    try {
      const file = await fetch(name);
      if (file.ok) styles.set(name, new Response(await file.blob(), { headers: file.headers }));
    } catch {
      // The page asks for it itself then
    }
  }));
  return new Response(html, { status: response.status, statusText: response.statusText, headers: response.headers });
}

async function open(request) {
  const address = addressOf(request.url);
  const earlier = coming.get(address);
  if (earlier && earlier.readyAt) {
    coming.delete(address);
    if (Date.now() - earlier.readyAt < FRESH_MS) return earlier.page;
  }
  const stop = new AbortController();
  const answer = fetch(request, { signal: stop.signal });
  const first = await Promise.race([answer.catch(() => "none"), wait(PATIENCE_MS).then(() => "slow")]);
  if (first === "none") return (await ownPage("")) ?? Response.error();
  if (first !== "slow") return presentable(first);
  const loader = await ownPage("loading");
  if (!loader) return answer;

  const entry = { readyAt: 0, stop };
  entry.page = answer.then(presentable).then(complete).then((page) => {
    entry.readyAt = Date.now();
    return page;
  });
  entry.page.catch(() => {});
  coming.set(address, entry);
  return loader;
}

/** The loader asks this until the page is there: 204 is "open it now", 503 is "no internet". */
async function isThere(address) {
  const entry = coming.get(address);
  // The browser may have stopped and restarted this file in between. Opening the page again is the way on
  if (!entry) return new Response(null, { status: 204 });
  const result = await Promise.race([entry.page.then(() => 204, () => 503), wait(GIVE_UP_MS).then(() => 503)]);
  if (result === 503) {
    coming.delete(address);
    // Or the browser would make the next try wait for this one
    entry.stop.abort();
  }
  return new Response(null, { status: result });
}

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.mode === "navigate") event.respondWith(open(event.request));
  else if (url.origin !== self.location.origin) return;
  else if (styles.has(url.pathname)) event.respondWith(styles.get(url.pathname).clone());
  else if (url.pathname === "/is-page-there") event.respondWith(isThere(addressOf(event.request.headers.get("X-Page") || "")));
});
