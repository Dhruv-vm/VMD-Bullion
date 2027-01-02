// Opens the site like a visitor would and checks that it really works. Usage: node health_check.mjs [version]
const SITE = (process.env.SITE_URL ?? "https://vmd-bullion.vmdportfolio.workers.dev").replace(/\/$/, "");
const wanted = process.argv[2];
const TRIES = Number(process.env.HEALTH_TRIES ?? 12);
const WAIT_MS = 10_000;
const headers = {
  "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
  "accept-language": "en-IN,en;q=0.9",
  accept: "text/html,application/xhtml+xml,image/*,*/*;q=0.8",
};
const get = (path) => fetch(SITE + path, { headers, signal: AbortSignal.timeout(20_000) });

async function check() {
  const page = await get("/");
  const html = await page.text();
  if (page.status !== 200) throw new Error(`The page answers ${page.status}`);
  const shown = html.match(/name="app-version" content="([^"]+)"/)?.[1];
  if (wanted && shown !== wanted) throw new Error(`Still showing version ${shown ?? "without a number"}, not ${wanted}`);
  if (!/₹\s*(<!-- -->)?\s*(<\/span>)?\s*\d{1,2},\d{3}/.test(html)) throw new Error("There is no rate on the page");
  for (const file of [...new Set(html.match(/\/_next\/static\/[^"'\\\s)]+\.(?:css|js)/g) ?? [])].slice(0, 40)) {
    const { status } = await get(file);
    if (status !== 200) throw new Error(`${file} answers ${status}`);
  }
  const card = await get("/share-card");
  if (card.status !== 200 || !card.headers.get("content-type")?.startsWith("image/png")) throw new Error(`The shared picture answers ${card.status}`);
  return shown;
}

for (let attempt = 1; ; attempt++) {
  try {
    const version = await check();
    console.log(`The site is healthy${version ? `, version ${version}` : ""}.`);
    break;
  } catch (error) {
    console.log(`Check ${attempt} of ${TRIES}: ${error.message}`);
    if (attempt >= TRIES) process.exit(1);
    await new Promise((done) => setTimeout(done, WAIT_MS));
  }
}
