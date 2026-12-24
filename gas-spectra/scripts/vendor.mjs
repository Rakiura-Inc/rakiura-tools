// Copies the page's two third-party files from node_modules into public/vendor, so the page loads them from its
// own address: Plotly.js (the plot), Inter (body text) and Fraunces (headings). public/vendor is not in git.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const vendor = join(here, "public", "vendor");
const modules = join(here, "node_modules");

const files = [
  [join(modules, "plotly.js-basic-dist-min", "plotly-basic.min.js"), "plotly-basic.min.js"],
  [join(modules, "@fontsource-variable", "inter", "files", "inter-latin-wght-normal.woff2"), "inter-latin.woff2"],
  [join(modules, "@fontsource-variable", "fraunces", "files", "fraunces-latin-wght-normal.woff2"), "fraunces-latin.woff2"],
];

mkdirSync(vendor, { recursive: true });
for (const [from, to] of files) {
  copyFileSync(from, join(vendor, to));
  console.log(`public/vendor/${to}`);
}
