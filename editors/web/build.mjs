// Bundle the editor into files in the Python package: npm run build. npm run check fails when those files are
// not what the sources build, as CI checks. editor.js is the editor; docx.js is the Word viewer, loaded on demand.

import * as esbuild from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const STATIC = "../../src/techwright/web/static/";
const BUNDLES = [
  { entry: "src/editor.js", output: "editor.js", what: "The editor of techwright web" },
  { entry: "src/docx.js", output: "docx.js", what: "The Word viewer of techwright web" },
];

let stale = false;
for (const bundle of BUNDLES) {
  const output = fileURLToPath(new URL(STATIC + bundle.output, import.meta.url));
  const result = await esbuild.build({
    entryPoints: [fileURLToPath(new URL(bundle.entry, import.meta.url))],
    bundle: true,
    minify: true,
    format: "iife",
    target: ["es2022"],
    legalComments: "eof",
    loader: { ".code-snippets": "json" },
    banner: { js: `/* ${bundle.what}, built from editors/web with npm run build: do not edit by hand. */` },
    write: false,
    outfile: output,
  });
  const built = result.outputFiles[0].text;
  if (process.argv.includes("--check")) {
    let shipped = "";
    try { shipped = readFileSync(output, "utf8"); } catch { /* not built yet */ }
    if (shipped !== built) {
      console.error(`src/techwright/web/static/${bundle.output} is not what editors/web builds: run npm run build in editors/web`);
      stale = true;
    } else console.log(`${bundle.output} is up to date`);
  } else {
    writeFileSync(output, built);
    console.log(`wrote src/techwright/web/static/${bundle.output}: ${(built.length / 1024).toFixed(0)} KB`);
  }
}
if (stale) process.exit(1);
