// Reads "wrangler deployments list --json" from stdin. Prints the version that is live, or with "list" the live one and the ones
// before it. "Before" goes by when each was first published, so going back twice goes two versions back, not back and forth.
let text = "";
for await (const part of process.stdin) text += part;
const deployments = JSON.parse(text.slice(text.indexOf("["))).sort((a, b) => a.created_on.localeCompare(b.created_on));
const versions = new Map();
const broken = new Set();
let live = null;
for (const d of deployments) {
  const id = [...(d.versions ?? [])].sort((a, b) => b.percentage - a.percentage)[0]?.version_id;
  if (!id) continue;
  if (!versions.has(id)) versions.set(id, { id, order: versions.size, at: d.created_on, note: d.annotations?.["workers/message"] ?? "" });
  // publish.sh writes this when a version failed its check, so that nobody goes back to that one
  if (live && (d.annotations?.["workers/message"] ?? "").startsWith("Back from v")) broken.add(live.id);
  live = versions.get(id);
}
if (!live) process.exit(1);
if (process.argv[2] === "list") {
  const earlier = [...versions.values()].filter((v) => v.order < live.order && !broken.has(v.id)).sort((a, b) => b.order - a.order);
  for (const [i, { id, at, note }] of [live, ...earlier].slice(0, 10).entries()) {
    const when = new Date(at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" });
    console.log(`${id}\t${i === 0 ? "live now" : `${i} back`}\t${when}\t${note}`);
  }
} else console.log(live.id);
