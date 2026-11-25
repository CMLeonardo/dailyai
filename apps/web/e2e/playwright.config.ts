import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  retries: 0,
  workers: 1, // the API stub has a global mode
  reporter: [["list"]],
  use: {
    baseURL,
    ...devices["Pixel 7"],
    // localhost is a secure context, so service workers work as on the phone (HTTPS).
  },
});
