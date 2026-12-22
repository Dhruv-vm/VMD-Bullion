// Starts the "KJPL Rate Collector" workflow on time. GitHub's own schedule often runs hours late.
// Needs one secret, GITHUB_TOKEN: a fine-grained GitHub key for this repository with Actions: Read and write.

const WORKFLOW = "https://api.github.com/repos/Dhruv-vm/VMD-Bullion/actions/workflows/kjpl-collector.yml";
const BRANCH = "develop";

// One trigger, "15,45 4,13 * * MON-SAT" in UTC. In India: 9:45 am and 6:45 pm, each with a backup 30 minutes later.

function github(env, path, init = {}) {
  return fetch(WORKFLOW + path, {
    ...init,
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "vmd-rate-timer",
    },
  });
}

/** True when a run started earlier in this same UTC hour has worked or is still going. */
async function firstRunIsFine(env, now) {
  const since = `${new Date(now).toISOString().slice(0, 13)}:00:00Z`;
  const res = await github(env, `/runs?per_page=20&created=${encodeURIComponent(`>=${since}`)}`);
  if (!res.ok) return false;
  const { workflow_runs: runs = [] } = await res.json();
  return runs.some((r) => r.status !== "completed" || r.conclusion === "success");
}

export default {
  async scheduled(event, env) {
    if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN is not set yet, so the collection was not started.");
    const isBackup = new Date(event.scheduledTime).getUTCMinutes() >= 30;
    if (isBackup && (await firstRunIsFine(env, event.scheduledTime))) {
      console.log("The first collection is fine, so the backup was not needed.");
      return;
    }
    const res = await github(env, "/dispatches", { method: "POST", body: JSON.stringify({ ref: BRANCH }) });
    if (!res.ok) throw new Error(`GitHub refused to start the collection: ${res.status} ${(await res.text()).slice(0, 200)}`);
    console.log("Collection started.");
  },
};
