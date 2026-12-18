import { build } from "esbuild";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const common = {
  bundle: true,
  minify: true,
  platform: "browser",
  target: "es2022",
  loader: { ".ttf": "file" },
  legalComments: "linked",
  plugins: [
    {
      name: "sanitizer",
      setup(build) {
        build.onResolve({ filter: /\/dompurify\/dompurify\.js$/ }, () => ({
          path: require.resolve("dompurify"),
        }));
      },
    },
  ],
  metafile: true,
};
const result = await build({
  ...common,
  stdin: {
    contents:
      'import * as editor from "./node_modules/monaco-editor/esm/vs/editor/editor.api.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/python/register.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/cpp/register.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/typescript/register.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/javascript/register.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/sql/register.js"; import "./node_modules/monaco-editor/esm/vs/languages/definitions/java/register.js"; window.monaco=editor;',
    resolveDir: process.cwd(),
  },
  outfile: "public/monaco/editor.js",
});
const inputs = Object.keys(result.metafile.inputs);
if (
  inputs.some(
    (p) => p.includes("monaco-editor/") && p.includes("/dompurify/"),
  ) ||
  !inputs.some((p) => p.includes("node_modules/dompurify/dist/"))
)
  throw Error("Unexpected Monaco sanitizer");
await build({
  ...common,
  entryPoints: ["./node_modules/monaco-editor/esm/vs/editor/editor.worker.js"],
  outfile: "public/monaco/worker.js",
});

