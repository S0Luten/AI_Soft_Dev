import { copyFile, mkdir } from "node:fs/promises";
import { build } from "esbuild";

await mkdir("dist", { recursive: true });
await build({
  entryPoints: ["src/app.jsx"],
  bundle: true,
  minify: true,
  target: "chrome110",
  outfile: "dist/app.js",
  legalComments: "linked",
});
await copyFile("index.html", "dist/index.html");
