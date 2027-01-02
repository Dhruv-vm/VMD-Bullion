<div align="center">

<img src="docs/branding/banner.webp" alt="VMD Bullion: know the rate before you buy. Today's 22K gold rate on a computer and a phone." width="100%" />

<br />
<br />

**Today's 22K gold rate. Live prices. An honest guess at the next rate.**

VMD Bullion turns a trade full of crowded price boards into one page anyone can read: what gold is today, what your weight costs, where the market is moving, and how far to trust the forecast.

<br />

<img alt="Next.js 16" src="https://img.shields.io/badge/Next.js-16-5E0F2B?style=flat-square&logo=nextdotjs&logoColor=FFF8EA" />
<img alt="React 19" src="https://img.shields.io/badge/React-19-5E0F2B?style=flat-square&logo=react&logoColor=F4B223" />
<img alt="TypeScript 5" src="https://img.shields.io/badge/TypeScript-5-5E0F2B?style=flat-square&logo=typescript&logoColor=F4B223" />
<img alt="Tailwind CSS 4" src="https://img.shields.io/badge/Tailwind_CSS-4-5E0F2B?style=flat-square&logo=tailwindcss&logoColor=F4B223" />
<img alt="Python" src="https://img.shields.io/badge/Python-collectors-5E0F2B?style=flat-square&logo=python&logoColor=F4B223" />
<img alt="Neon Postgres" src="https://img.shields.io/badge/Neon-Postgres-5E0F2B?style=flat-square&logo=postgresql&logoColor=F4B223" />
<img alt="Cloudflare Workers" src="https://img.shields.io/badge/Cloudflare-Workers-F4B223?style=flat-square&logo=cloudflare&logoColor=5E0F2B" />

<br />
<br />

[**Open the site**](https://vmd-bullion.vmdportfolio.workers.dev) &nbsp;·&nbsp;
[What it does](#what-it-does) &nbsp;·&nbsp;
[The estimate](#the-estimate) &nbsp;·&nbsp;
[The bot harness](#the-bot-harness) &nbsp;·&nbsp;
[Run it](#run-it)

</div>

<br />

> [!NOTE]
> The site is in its trial run until 1 January 2027, so search engines are asked not to list it yet. The estimate is an experiment, not financial advice. Check with your jeweller before you buy or sell.

<br />

<table>
<tr>
<td valign="top" width="33%">

**The product**<br />
[The identity](#the-identity)<br />
[What it does](#what-it-does)<br />
[Days that are not normal](#days-that-are-not-normal)

</td>
<td valign="top" width="33%">

**The hard parts**<br />
[The estimate](#the-estimate)<br />
[The bot harness](#the-bot-harness)<br />
[Security](#security)

</td>
<td valign="top" width="33%">

**The build**<br />
[How it works](#how-it-works) · [Technology](#technology)<br />
[Project structure](#project-structure)<br />
[Run it](#run-it) · [Tests](#tests) · [Publish it](#publish-it)

</td>
</tr>
</table>

<br />

<a name="the-identity"></a>
<img src="docs/branding/band-identity.webp" alt="1. Poured, not drawn. The V is a gold bar, the M is the mould it drops into, the D closes the seal." width="100%" />

## The identity

<table>
<tr>
<td width="26%" align="center" valign="middle"><img src="docs/branding/logo-cast.svg" width="200" alt="The logo animating: a gold bar drops into its mould" /></td>
<td valign="middle">

Gold is cast, so the logo is too. The bar drops into its mould when the site opens, waits above it when you're offline, and lands beside it when a link is wrong.

The same bar shape becomes the hero on a phone, the calculator on a computer, the pattern behind every notice, and the frame around the picture you share.

</td>
</tr>
</table>

<img src="docs/branding/identity-logo.webp" alt="The logo on maroon, on turmeric gold, and with the name on ivory" width="100%" />
<img src="docs/branding/identity-colours.webp" alt="Colours: maroon 5E0F2B, deep maroon 470A20, turmeric gold F4B223, ivory FFF8EA, white" width="100%" />
<img src="docs/branding/identity-type.webp" alt="Type: Unbounded Bold for the rate and titles, Geist for everything you read" width="100%" />

<sub>Maroon and turmeric come from the temple jewellery box, not from a trading screen. Gold text never goes on white or ivory: it's too pale to read.</sub>

<br />

<a name="what-it-does"></a>
<img src="docs/branding/band-buyers.webp" alt="2. One number, first. The 22K rate, what your weight costs, and why it moved, in plain words." width="100%" />

## What it does

<img src="docs/branding/showcase-buyers.webp" alt="Price by weight, the last seven rates, live market prices and the phone view" width="100%" />

<table>
<tr>
<td width="50%" valign="top"><img src="docs/branding/icons/rate.svg" width="56" alt="" /><br /><b>Today's 22K rate</b><br />Set by the Chennai jewellers' association (MJDTA), with the time it was set and the change since the day before.</td>
<td width="50%" valign="top"><img src="docs/branding/icons/weight.svg" width="56" alt="" /><br /><b>How much gold?</b><br />1 gram, 1 sovereign, 10 grams or any weight you type, with and without GST.</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/branding/icons/live.svg" width="56" alt="" /><br /><b>Live market prices</b><br />World gold and silver, the dollar and Indian contracts. A price flashes green when it rises and red when it falls.</td>
<td width="50%" valign="top"><img src="docs/branding/icons/bars.svg" width="56" alt="" /><br /><b>Gold bars in five cities</b><br />Chennai, Bengaluru, Mumbai, Coimbatore and Hyderabad, in one row while they are the same.</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="docs/branding/icons/news.svg" width="56" alt="" /><br /><b>News that could move gold</b><br />The last 24 hours of headlines, split into "could push gold up" and "could push gold down", with the rest one click away.</td>
<td width="50%" valign="top"><img src="docs/branding/icons/share.svg" width="56" alt="" /><br /><b>Share today's rate</b><br />A shared link carries a picture with the rate at that moment, drawn on the server. Nobody can change its price by editing the link.</td>
</tr>
</table>

### Days that are not normal

<img src="docs/branding/showcase-days.webp" alt="Four states: a holiday, no internet, a wrong address, and the picture on a shared link" width="100%" />

The page never passes an old rate off as new.

| When | What the page says |
|---|---|
| **Sunday** | The market is closed on Sundays, so this is Saturday's rate (or Friday's, when Saturday had none) |
| **Before 11:15 am** | Today's rate isn't out yet, and when it usually comes |
| **After 11:15 am, still nothing** | Due to a holiday, this is yesterday's rate. Said only when the rate was looked for that morning; if the check failed, it says that instead |
| **Markets shut** | "Markets are closed", with the time prices last moved |
| **No internet** | No rate at all, until the device is back online |

The holiday message needs no list to keep up to date. The page goes by whether a rate came.

### The bill, before the shop

At the end of the page: type the weight and the shop's VA (making and wastage). The page shows the gold, the VA, 3% GST and what you pay: `rate x grams + VA % + GST`.

### Festival banners

<img src="docs/branding/festivals.webp" alt="The festival banners, each drawn from the gold bar in the logo" width="100%" />

On 22 occasions in 2027, from Pongal and Holi to Independence Day and Deepavali, the site dresses up by itself: a greeting as it opens, a banner under the rate, a card once a day on phones and a wish on the shared picture. It all leaves at midnight in India. Every picture is drawn from the gold bar in the logo. The days are in `frontend/lib/festivals.ts`; most move every year, so the next year's are added each December.

<sub>Screens are from the real site with the prices of 23 December 2026. The holiday screen is a rehearsal.</sub>

<br />

<a name="the-estimate"></a>
<img src="docs/branding/band-estimate.webp" alt="3. A guess that shows its score. It learns from every new rate and tells you how far off it has been." width="100%" />

## The estimate

<img src="docs/branding/showcase-estimate.webp" alt="The estimate: the guess, the likely range, past days with how far off each was, and its record" width="100%" />

Chennai's rate follows the world gold price in rupees, but is set only once or twice a day. In between, the gap between the two drifts from its usual size, and the next rate tends to close it. That gap is the one input of a small ridge regression, which makes half of the guess. The other half comes from the Indian price of a 1 kg gold bar, which already has the duty and local demand in it.

| Tested on 44 past rates | Average miss for a gram |
|---|---|
| Saying "no change" every time | ₹107 |
| World price only | ₹85 |
| **This model** | **₹81** |

It was right about up or down **28 times out of 41**.

- **No peeking.** Each past rate is predicted only from what was known 30 minutes before it came out.
- **The bar price has to help.** It could be tested on 18 rates (₹57 against ₹67), which may still be luck. It is measured again after every rate and used only while it helps.
- **No guess on Sundays**, because no rate comes out.
- **Fresh prices count for more.** A past day whose world price was already hours old teaches the model less: half as much at 12 hours.
- **Small on purpose.** With this little history, XGBoost did worse than guessing "no change", so it isn't used.
- **News has a small say, prices decide.** The day's stories can move the guess by at most 0.2%, about ₹23 a gram. Over 47 past rates that missed by ₹78.9 against ₹79.1 without it, so it is there but can't mislead. A bigger say made the guesses worse.

<sub>Record as of 26 December 2026. The live page shows the current one. Method and rejected ideas: <a href="backend/app/services/prediction/next_rate_model.py"><code>next_rate_model.py</code></a>.</sub>

<br />

<a name="the-bot-harness"></a>
<img src="docs/branding/band-harness.webp" alt="4. Bots stop here. AI crawlers and scraping tools are turned away, whatever they say." width="100%" />

## The bot harness

<img src="docs/branding/harness.webp" alt="What happens to an AI crawler, a scraping tool, a rule breaker, a clever prompt and a trick address, and to a person in a browser" width="100%" />

The rules are fixed code. The site has no AI that reads requests, so "ignore your instructions" is only text. Search engines and link previews are welcome.

This raises the effort it takes to copy the prices. It can't make a public page impossible to copy, and an agent driving a normal browser looks like a person until it hits the limits.

## Security

<table>
<tr>
<td width="33%" valign="top"><img src="docs/branding/icons/pass.svg" width="56" alt="" /><br /><b>Signed pass</b><br />The API answers only the site's own page, with a 12-hour pass tied to the browser that got it.</td>
<td width="33%" valign="top"><img src="docs/branding/icons/limit.svg" width="56" alt="" /><br /><b>Request limits</b><br />Counted for each visitor and address by the site and again by Cloudflare.</td>
<td width="33%" valign="top"><img src="docs/branding/icons/price.svg" width="56" alt="" /><br /><b>Price sanity check</b><br />A live price that jumps further than a real market would is thrown away.</td>
</tr>
<tr>
<td width="33%" valign="top"><img src="docs/branding/icons/database.svg" width="56" alt="" /><br /><b>No path to the database</b><br />Visits read a ready copy. Only the timer opens the database, read-only.</td>
<td width="33%" valign="top"><img src="docs/branding/icons/shield.svg" width="56" alt="" /><br /><b>Locked-down page</b><br />HTTPS only, a content security policy, no framing, and only GET and HEAD on pages.</td>
<td width="33%" valign="top"><img src="docs/branding/icons/trap.svg" width="56" alt="" /><br /><b>Trick addresses</b><br />Encoded paths such as <code>/%61pi/site</code> are tested for and lead nowhere.</td>
</tr>
</table>

Found a hole? Write to the address in [`security.txt`](frontend/public/.well-known/security.txt) instead of opening a public issue.

<br />

<a name="how-it-works"></a>
<img src="docs/branding/band-engineering.webp" alt="5. Visits never touch the database. A timer pours one copy after each collection, and everyone reads that." width="100%" />

## How it works

```mermaid
flowchart LR
    subgraph collect["Collect, on a timer"]
        T["Cloudflare timer<br/>19 rate runs, 3 news runs"] --> A["GitHub Actions<br/>Python collectors"]
        A --> DB[("Neon Postgres<br/>every rate kept")]
    end
    subgraph pour["Pour one copy"]
        W["Site timer<br/>10 and 25 minutes later"] --> C["Rates, news and<br/>the trained estimate"]
        C --> KV[("Cloudflare KV")]
    end
    subgraph serve["Serve"]
        G["Gate<br/>bots, pass, limits"] --> S["VMD Bullion Worker"]
        L["Live market prices"] --> S
    end
    DB --> W
    KV --> S
    U(["Visitor"]) --> G

    classDef gold fill:#F4B223,stroke:#5E0F2B,color:#5E0F2B
    classDef maroon fill:#5E0F2B,stroke:#F4B223,color:#FFF8EA
    class DB,KV gold
    class S,G,U maroon
```

- **One copy for everyone.** The database can sleep: a thousand visitors read it as often as one, which is not at all.
- **Ready for a crowd.** The free plan answers 100,000 requests a day. Pictures, code and icons don't count, links from Instagram or WhatsApp share one ready page, and open pages ask for prices every 10 seconds on a quiet day and every 60 on a busy one.
- **Light enough for a free plan.** Cloudflare allows 10 ms of computing for a request. A price check usually takes about 2.
- **The share picture is hand-built.** The usual way of drawing it needs far more computing, so [`card.ts`](frontend/lib/server/card.ts) lays ready-made letters on a ready-made background in a few milliseconds.
- **No supplier names reach the browser.** Every product is renamed on the server.

## Technology

| | |
|---|---|
| **Website** | Next.js 16 (App Router) · React 19 · TypeScript 5 · Tailwind CSS 4 |
| **Hosting** | Cloudflare Workers, KV, timers and rate limits · built with vinext |
| **Collectors** | Python on GitHub Actions, started on time by a Cloudflare timer |
| **Data** | Neon Postgres · SQLAlchemy · Alembic |
| **Estimate** | Ridge regression, written in Python and in TypeScript, with the bar price on the website only |
| **Research API** | FastAPI. The website doesn't need it |

## Project structure

```text
VMD-Bullion/
├── frontend/                  The website
│   ├── app/                   Page, private API, share picture, "not found" and error pages
│   ├── components/bullion/    Hero, price tables, estimate, news, footer, notices
│   ├── lib/server/            Gate, live prices, saved copy, estimate, share picture
│   ├── public/                Brand files, offline page, security.txt
│   └── worker/                Where the site starts on Cloudflare
├── backend/                   Collectors' code, research API, the estimate in Python, tests
├── scripts/                   What GitHub Actions runs to collect rates and news
├── deploy/cloudflare/         The timer that starts each collection
├── data/                      The archive the estimate learns from
└── docs/                      Architecture, data, ML, operations and branding
```

## Run it

You need Node.js 22.19 or newer and a Neon Postgres address.

```bash
git clone -b develop https://github.com/Dhruv-vm/VMD-Bullion.git
cd VMD-Bullion/frontend
npm install
DATABASE_URL="postgresql://…" npm run dev
```

Open <http://localhost:3000>. Settings are listed in [ENVIRONMENT_VARIABLES.md](docs/development/ENVIRONMENT_VARIABLES.md). Never commit real values.

<details>
<summary><b>Collectors and research API</b></summary>
<br />

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-api.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

</details>

## Tests

```bash
cd frontend && npm test && npm run lint && npx tsc --noEmit     # 34 tests
cd backend  && pytest tests/                                    # 367 pass, 1 skipped
```

<sub>Counts from 23 December 2026. Two backend test files need PyTorch and run only on GitHub.</sub>

## Publish it

```bash
cd frontend
npm run build:cloudflare
npm run deploy:cloudflare
```

The Worker needs two secrets, `DATABASE_URL` and `SITE_SECRET`. More in [Hosting on Cloudflare](docs/development/ENVIRONMENT_VARIABLES.md#hosting-on-cloudflare).

<br />

<div align="center">

<img src="docs/branding/identity-logo.webp" alt="" width="60%" />

**Know the rate before you buy.**

Designed and built by **Dhruv** · [Portfolio](https://dhruv.vmdportfolio.workers.dev) · [GitHub](https://github.com/Dhruv-vm)

<sub>© 2026 Dhruv. No licence file is included yet, so please ask before reusing the code, the logo or the artwork.</sub>

</div>
