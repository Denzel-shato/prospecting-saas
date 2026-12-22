import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { readFileSync } from "node:fs";

export default defineConfig(({ command }) => {
  const file = command === "build" && process.env.NIGHTJAR_PRIVATE_BATCH;
  const apiOrigin = process.env.PROSPECTR_API_ORIGIN || "http://127.0.0.1:8765";
  return {
    plugins: [
      viteSingleFile(),
      {
        name: "nightjar-dev-server-marker",
        transformIndexHtml(html) {
          return command === "serve"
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
