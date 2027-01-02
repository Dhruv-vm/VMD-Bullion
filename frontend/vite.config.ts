import { defineConfig, type Plugin } from "vite";
import vinext from "vinext";
import { cloudflare } from "@cloudflare/vite-plugin";

/** Gives browsers without the small-screen units (svh, dvh) the plain one, vh. They would drop those heights and sizes altogether. */
const plainHeights: Plugin = {
  name: "plain-heights",
  enforce: "post",
  generateBundle(_, files) {
    for (const file of Object.values(files)) {
      if (file.type !== "asset" || !file.fileName.endsWith(".css")) continue;
      file.source = String(file.source).replace(/([^{};]+)\{([^{}]*\d[sd]vh[^{}]*)\}/g, (rule, name, body) =>
        `${name}{${body.replace(/(\d)[sd]vh/g, "$1vh")}}@supports (height:1svh){${rule}}`);
    }
  },
};

export default defineConfig({
  // What the visitor's browser gets, so that older phones can run it too. What it can't translate is in lib/old-browsers.ts
  environments: { client: { build: { target: ["chrome87", "edge88", "firefox78", "safari14"] } } },
  plugins: [
    vinext(),
    cloudflare({
      viteEnvironment: {
        name: "rsc",
        childEnvironments: ["ssr"],
      },
    }),
    plainHeights,
  ],
});
