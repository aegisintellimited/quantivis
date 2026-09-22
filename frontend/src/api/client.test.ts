/**
 * @vitest-environment node
 */
import * as fs from "node:fs";
import * as path from "node:path";
import { describe, expect, it } from "vitest";
import { build } from "vite";
import { apiClient } from "./client";

describe("apiClient production API routing (v1.0.1 regression test)", () => {
  it("does not have localhost:8000 configured as baseURL in runtime apiClient", () => {
    // Under no circumstances should the shared apiClient have localhost:8000 as its baseURL.
    // In production it must be same-origin (""), while in test it may be overridden via VITE_API_BASE_URL.
    expect(apiClient.defaults.baseURL).not.toContain("localhost:8000");
  });

  it("ensures a production Vite build without VITE_API_BASE_URL does not produce http://localhost:8000", async () => {
    // Simulates the exact production Docker build environment where VITE_API_BASE_URL is unset.
    // Vite must bundle same-origin empty string ("") and never bake in "http://localhost:8000".
    const result = await build({
      configFile: false,
      build: {
        write: false,
        lib: {
          entry: path.resolve(__dirname, "./client.ts"),
          formats: ["es"],
        },
      },
    });

    const output = Array.isArray(result) ? (result[0] as any).output : (result as any).output;
    const bundleCode = output[0].code;

    expect(bundleCode).not.toContain("http://localhost:8000");
    expect(bundleCode).not.toContain("localhost:8000");
  });

  it("verifies static production build output in dist/ contains no http://localhost:8000", () => {
    const distAssetsDir = path.resolve(__dirname, "../../dist/assets");
    if (fs.existsSync(distAssetsDir)) {
      const jsFiles = fs.readdirSync(distAssetsDir).filter((file) => file.endsWith(".js"));
      expect(jsFiles.length).toBeGreaterThan(0);
      for (const file of jsFiles) {
        const content = fs.readFileSync(path.join(distAssetsDir, file), "utf-8");
        expect(content).not.toContain("http://localhost:8000");
      }
    }
  });
});
