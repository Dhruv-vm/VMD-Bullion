// Starts the rate and news collections on time. GitHub's own schedule often runs hours late.
// Needs one secret, GITHUB_TOKEN: a fine-grained GitHub key for this repository with Actions: Read and write.

const WORKFLOWS = "https://api.github.com/repos/Dhruv-vm/VMD-Bullion/actions/workflows/";
const BRANCH = "develop";
const RATES = "kjpl-collector.yml";
const NEWS = "news-collector.yml";

// UTC time -> workflow, with Indian time beside it. Every time here must match the trigger in wrangler.jsonc.
// MJDTA usually publishes between 9:25 and 9:50 am but was as late as 10:09, and sometimes changes
// in the afternoon: between 2:30 and 6:05 pm in the days seen so far, so that stretch is checked every half hour.
const PLAN = {
  "03:45": NEWS, // 9:15 am, so the news is in before the morning rate
  "04:15": RATES, // 9:45 am
  "04:45": RATES, // 10:15 am
  "05:15": RATES, // 10:45 am
  "09:15": NEWS, // 2:45 pm
  "09:45": RATES, // 3:15 pm
  "10:15": RATES, // 3:45 pm
  "10:45": RATES, // 4:15 pm
  "11:15": RATES, // 4:45 pm
  "11:45": RATES, // 5:15 pm
  "12:15": RATES, // 5:45 pm
  "12:45": RATES, // 6:15 pm
  "13:15": RATES, // 6:45 pm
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
