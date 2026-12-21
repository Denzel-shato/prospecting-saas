import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { readFileSync } from "node:fs";
export default defineConfig(({ command }) => {
  const file = command === "build" && process.env.NIGHTJAR_PRIVATE_BATCH;
  return {
    plugins: [viteSingleFile()],
    define: {
      __BATCH__: file
        ? JSON.stringify(JSON.parse(readFileSync(file, "utf8")))
        : "null",
    },
    build: {
      target: "es2020",
      outDir: file ? "dist/private" : "dist",
      cssCodeSplit: false,
    },
  };
});
