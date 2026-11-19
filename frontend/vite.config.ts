import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In Docker the API is reachable as http://api:8000; locally it is published on the host.
const apiProxyTarget = process.env.VITE_API_PROXY_TARGET ?? "http://localhost:8001";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // Same-origin API access: the browser talks to Vite, Vite forwards /api to FastAPI.
    // This keeps the refresh-token cookie first-party and avoids CORS in development.
    proxy: {
      "/api": { target: apiProxyTarget },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    // Fixed zone so timezone tests do not depend on the machine running them.
    env: { TZ: "UTC" },
    restoreMocks: true,
  },
});
