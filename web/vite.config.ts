import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    // The server checks Origin, so for `npm run dev` JARVIS_SITE_ORIGIN must list this page's
    // address (http://127.0.0.1:5173). The proxy does not rewrite it.
    proxy: { "/api": { target: "http://127.0.0.1:8000", ws: true } },
  },
});
