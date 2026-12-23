import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  server: {
    port: 47631,
    proxy: {
      "/api": "http://127.0.0.1:47630",
      "/ws": { target: "ws://127.0.0.1:47630", ws: true },
    },
  },
});
