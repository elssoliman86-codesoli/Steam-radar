// Production build: esbuild (TS/JSX bundle) + Tailwind v4 compiler (CSS) + static assets -> dist/
import { build, context, transform } from "esbuild";
import { compile } from "tailwindcss";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dist = path.join(root, "dist");
const watch = process.argv.includes("--watch");
const require = createRequire(import.meta.url);

const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]);
const hash = (s) => createHash("sha1").update(s).digest("hex").slice(0, 8);

async function css() {
  const source = fs.readFileSync(path.join(root, "src/index.css"), "utf8");
  const compiler = await compile(source, {
    base: path.join(root, "src"),
    async loadStylesheet(id, base) {
      const file = id === "tailwindcss" ? require.resolve("tailwindcss/index.css")
        : id.startsWith("tailwindcss/") ? require.resolve(id + ".css")
        : path.resolve(base, id);
      return { path: file, base: path.dirname(file), content: fs.readFileSync(file, "utf8") };
    },
  });
  const files = [path.join(root, "index.html"), ...walk(path.join(root, "src")).filter((f) => /\.(tsx?|css)$/.test(f))];
  const candidates = new Set();
  for (const f of files)
    for (const t of fs.readFileSync(f, "utf8").match(/[^\s"'`<>{}(),;|\\]+/g) ?? []) candidates.add(t);
  const out = compiler.build([...candidates]);
  return (await transform(out, { loader: "css", minify: true })).code;
}

async function assemble(jsFile) {
  const styles = await css();
  const cssName = `app-${hash(styles)}.css`;
  fs.writeFileSync(path.join(dist, "assets", cssName), styles);
  const html = fs.readFileSync(path.join(root, "index.html"), "utf8")
    .replace("%CSS%", `/assets/${cssName}`).replace("%JS%", `/assets/${jsFile}`);
  fs.writeFileSync(path.join(dist, "index.html"), html);
}

function copyPublic() {
  const pub = path.join(root, "public");
  for (const f of walk(pub)) {
    const target = path.join(dist, path.relative(pub, f));
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.copyFileSync(f, target);
  }
}

fs.rmSync(dist, { recursive: true, force: true });
fs.mkdirSync(path.join(dist, "assets"), { recursive: true });
copyPublic();

const options = {
  entryPoints: [path.join(root, "src/main.tsx")], bundle: true, minify: !watch, sourcemap: watch,
  format: "esm", target: "es2020", jsx: "automatic", outdir: path.join(dist, "assets"),
  entryNames: "app-[hash]", metafile: true, logLevel: "info",
  define: { "process.env.NODE_ENV": JSON.stringify(watch ? "development" : "production") },
};
const jsName = (meta) => path.basename(Object.keys(meta.outputs).find((o) => o.endsWith(".js")));

if (watch) {
  const ctx = await context({ ...options, plugins: [{ name: "html", setup(b) {
    b.onEnd(async (r) => { if (!r.errors.length) await assemble(jsName(r.metafile)); });
  } }] });
  await ctx.watch();
  console.log("watching… (open the FastAPI server, it serves frontend/dist)");
} else {
  const r = await build(options);
  await assemble(jsName(r.metafile));
  console.log("built", dist);
}
