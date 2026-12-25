import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import cssInjectedByJsPlugin from "vite-plugin-css-injected-by-js";
import fs from "node:fs";
import path from "node:path";

// virtual:runtime-licences: the licence file of every package that ships in the page (package-lock entries not marked
// dev), read from node_modules at build time, for the Licences window. Build tools are left out.
function runtimeLicences() {
  const id = "virtual:runtime-licences";
  return {
    name: "runtime-licences",
    resolveId: (x) => (x === id ? "\0" + id : null),
    load(x) {
      if (x !== "\0" + id) return null;
      const lock = JSON.parse(fs.readFileSync("package-lock.json", "utf8")).packages;
      const out = Object.entries(lock).filter(([p, info]) => p && !info.dev).map(([p, info]) => {
        const file = fs.existsSync(p) ? fs.readdirSync(p).find((f) => /^(licen[cs]e|copying)([.-]|$)/i.test(f)) : null;
        const pkg = fs.existsSync(path.join(p, "package.json")) ? JSON.parse(fs.readFileSync(path.join(p, "package.json"), "utf8")) : {};
        const author = typeof pkg.author === "string" ? pkg.author : pkg.author?.name;
        return { name: p.split("node_modules/").pop(), version: info.version, licence: pkg.license || "see text", author,
          text: file ? fs.readFileSync(path.join(p, file), "utf8") : null };
      }).sort((a, b) => a.name.localeCompare(b.name));
      return `export default ${JSON.stringify(out)};`;
    },
  };
}

// Builds one self-contained classic IIFE script (a lib build) with the CSS injected by JS.
export default defineConfig({
  plugins: [react(), cssInjectedByJsPlugin(), runtimeLicences()],
  // React and some dependencies read process.env.NODE_ENV at runtime, which is undefined in a plain browser script,
  // so inline it as a literal.
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    lib: {
      entry: "src/main.jsx",
      name: "OpenPointUI",
      formats: ["iife"],
      fileName: () => "open-point-ui.js",
    },
    rollupOptions: {
      // No externals: the bundle must run with only a <script> tag. No import map, no CDN, no network.
      output: { inlineDynamicImports: true },
    },
  },
});
