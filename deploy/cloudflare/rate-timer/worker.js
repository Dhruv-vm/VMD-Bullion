// Starts the rate and news collections on time. GitHub's own schedule often runs hours late.
// Needs one secret, GITHUB_TOKEN: a fine-grained GitHub key for this repository with Actions: Read and write.

const WORKFLOWS = "https://api.github.com/repos/Dhruv-vm/VMD-Bullion/actions/workflows/";
const BRANCH = "develop";
const RATES = "kjpl-collector.yml";
const NEWS = "news-collector.yml";

// UTC time -> workflow, with Indian time beside it. Every time here must match the trigger in wrangler.jsonc.
// MJDTA usually publishes between 9:25 and 10:35 am, so from 9:20 to 11:00 it is checked every 5 minutes, and each check is
// saved about a minute later. The site copies it two minutes after each check (frontend/wrangler.jsonc). The rate sometimes
// changes in the afternoon, between 2:30 and 6:05 pm in the days seen so far, so it is checked every half hour from 2:00 to 7:00 pm.
// On 2 January 2027 it changed at 11:51 am, when nothing was looking, so it is also checked every 15 minutes from 11:15 am to 1:45 pm.
const PLAN = {
  "03:15": RATES, // 8:45 am, before the rate comes out: the estimate needs a fresh world price
  "03:25": RATES, // 8:55 am, in case the one before did not get through
  "03:45": NEWS, // 9:15 am, so the news is in before the morning rate
  "03:50": RATES, // 9:20 am
  "03:55": RATES,
  "04:00": RATES, // 9:30 am
  "04:05": RATES,
  "04:10": RATES,
  "04:15": RATES,
  "04:20": RATES,
  "04:25": RATES,
  "04:30": RATES, // 10:00 am
  "04:35": RATES,
  "04:40": RATES,
  "04:45": RATES,
  "04:50": RATES,
  "04:55": RATES,
  "05:00": RATES,
  "05:05": RATES,
  "05:10": RATES,
  "05:15": RATES,
  "05:20": RATES,
  "05:25": RATES,
  "05:30": RATES, // 11:00 am
  "05:45": RATES, // 11:15 am
  "06:00": RATES,
  "06:15": RATES,
  "06:30": RATES, // 12:00 noon
  "06:45": RATES,
  "07:00": RATES,
  "07:15": RATES,
  "07:30": RATES, // 1:00 pm
  "07:45": RATES,
  "08:00": RATES,
  "08:15": RATES, // 1:45 pm
  "08:30": RATES, // 2:00 pm
  "09:00": RATES, // 2:30 pm
  "09:15": NEWS, // 2:45 pm
  "09:30": RATES, // 3:00 pm
  "10:00": RATES, // 3:30 pm
  "10:30": RATES, // 4:00 pm
  "11:00": RATES, // 4:30 pm
  "11:30": RATES, // 5:00 pm
  "12:00": RATES, // 5:30 pm
  "12:30": RATES, // 6:00 pm
  "13:00": RATES, // 6:30 pm
  "13:30": RATES, // 7:00 pm
  "15:15": NEWS, // 8:45 pm
};

export default {
  async scheduled(event, env) {
    const now = new Date(event.scheduledTime);
    const workflow = PLAN[now.toISOString().slice(11, 16)];
    // No rates are published on Sundays, but news still matters for Monday
    if (!workflow || (workflow === RATES && now.getUTCDay() === 0)) return;
    if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN is not set yet, so nothing was started.");

    const res = await fetch(`${WORKFLOWS}${workflow}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "vmd-rate-timer",
      },
      body: JSON.stringify({ ref: BRANCH }),
    });
    if (!res.ok) throw new Error(`GitHub refused to start ${workflow}: ${res.status} ${(await res.text()).slice(0, 200)}`);
    console.log(`Started ${workflow}.`);
  },
};
