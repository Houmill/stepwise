import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  optimizeDeps: { exclude: ["@relate/relate-wasm"] },
  build: { target: "es2022" },
  test: { include: ["test/**/*.test.ts"] },
} as any);
