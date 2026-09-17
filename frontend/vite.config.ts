import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    allowedHosts: ["quantivis.aegisintel.ca"],
  },
  test: {
    testTimeout: 15000,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    // QUAN-14 Phase 2: real integration tests make genuine cross-container
    // network calls to the backend, and jsdom enforces real same-origin/CORS
    // semantics on XHR. Pinning jsdom's document origin to an already-allowed
    // CORS_ORIGINS entry (see backend/app/config.py) avoids adding a
    // test-only origin to the backend's CORS config.
    environmentOptions: {
      jsdom: {
        url: "http://localhost:5173",
      },
    },
  },
});
