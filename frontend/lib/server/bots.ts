/*
 * The rules for AI and scraping bots. They are fixed code: the site has no AI that reads requests, so words in a
 * request, a header or a headline are only ever text and cannot change what is allowed.
 * An agent driving a normal browser looks like a person and can't be told apart here; the request limits still apply to it.
 */

/** Asked in robots.txt to stay away, and refused if they come anyway. */
export const AI_BOTS = [
  "GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-User", "Claude-SearchBot", "Claude-Web", "anthropic-ai",
  "PerplexityBot", "Perplexity-User", "CCBot", "Bytespider", "Amazonbot", "Meta-ExternalAgent", "Meta-ExternalFetcher",
  "FacebookBot", "cohere-ai", "cohere-training-data-crawler", "Diffbot", "ImagesiftBot", "Omgilibot", "YouBot", "AI2Bot",
  "DuckAssistBot", "MistralAI-User", "PetalBot", "Timpibot", "FirecrawlAgent", "Webzio-Extended", "ICC-Crawler",
];

/** Google and Apple use these names only in robots.txt, for AI training. Their normal search bots stay welcome. */
export const AI_TRAINING_NAMES = ["Google-Extended", "Applebot-Extended"];

const TOOLS = [
  "python-requests", "python-urllib", "python-httpx", "aiohttp", "scrapy", "curl/", "wget/", "go-http-client", "okhttp",
  "axios/", "node-fetch", "undici", "got (", "libwww-perl", "java/", "httpclient", "headlesschrome", "phantomjs", "puppeteer",
  "playwright", "selenium", "httrack", "crawl4ai", "colly",
];

const REFUSED = [...AI_BOTS, ...TOOLS].map((name) => name.toLowerCase());

/** True for AI bots, scraping tools, and requests that don't say what they are. */
export function isRefusedBot(agent: string): boolean {
  const name = agent.trim().toLowerCase();
  return name === "" || REFUSED.some((bot) => name.includes(bot));
}

/** A link people never see, and robots.txt forbids. Whatever opens it is ignoring the rules. */
export const TRAP_PATH = "/rates-export";
const TRAPPED_MS = 60 * 60_000;

const shared = globalThis as { vmdTrapped?: Map<string, number> };
const trapped = () => (shared.vmdTrapped ??= new Map());

export function trap(visitor: string, now = Date.now()): void {
  const all = trapped();
  if (all.size > 5_000) for (const [k, until] of all) if (until < now) all.delete(k);
  all.set(visitor, now + TRAPPED_MS);
}

export function isTrapped(visitor: string, now = Date.now()): boolean {
  return (trapped().get(visitor) ?? 0) > now;
}
