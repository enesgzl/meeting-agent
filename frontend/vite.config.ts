import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = process.env.API ?? "http://127.0.0.1:8501";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    // Shipped inside the Python package, so users need no Node
    outDir: "../src/meeting_agent/web",
    emptyOutDir: true,
    assetsInlineLimit: 0, // the page's CSP allows no data: fonts
  },
  server: {
    host: "127.0.0.1",
    // The API only accepts requests from its own address
    proxy: { "/api": { target: api, changeOrigin: true, headers: { origin: api } } },
  },
});
