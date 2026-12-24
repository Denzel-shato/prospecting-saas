import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { readFileSync } from "node:fs";

export default defineConfig(({ command }) => {
  const cloud = process.env.PROSPECTR_CLOUD === "1" || process.env.VERCEL === "1" || process.env.CF_PAGES === "1";
  if (cloud && process.env.NIGHTJAR_PRIVATE_BATCH) {
    throw new Error("Private prospect batches must never be embedded in cloud builds.");
  }
  const file = command === "build" && process.env.NIGHTJAR_PRIVATE_BATCH;
  const apiOrigin = process.env.PROSPECTR_API_ORIGIN || "http://127.0.0.1:8765";
  return {
    plugins: [
      viteSingleFile(),
      {
        name: "nightjar-dev-server-marker",
        transformIndexHtml(html) {
          return command === "serve" || cloud
            ? html.replace("<head>", '<head><meta name="nightjar-server" content="1">')
            : html;
        },
      },
    ],
    define: {
      __BATCH__: file
        ? JSON.stringify(JSON.parse(readFileSync(file, "utf8")))
        : "null",
    },
    // Development uses the real FastAPI service, not the standalone browser store.
    server: {
      proxy: {
        "/api": {
          target: apiOrigin,
          changeOrigin: true,
        },
      },
    },
    build: {
      target: "es2020",
      outDir: file ? "dist/private" : "dist",
      cssCodeSplit: false,
    },
  };
});
