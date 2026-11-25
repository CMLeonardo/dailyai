import { expect, test, type APIRequestContext } from "@playwright/test";

const STUB = process.env.STUB_URL ?? "http://e2e-stub:8080";

async function setMode(request: APIRequestContext, mode: "ready" | "missing") {
  const response = await request.post(`${STUB}/__mode/${mode}`);
  expect(response.ok()).toBeTruthy();
}

test("shows today's pill in Portuguese", async ({ page, request }) => {
  await setMode(request, "ready");
  await page.goto("/");

  await expect(page.getByTestId("pill-total")).toHaveText("3 itens · 38 min");
  await expect(page.getByText("O destaque de hoje é como times")).toBeVisible();
  await expect(page.getByTestId("pill-item")).toHaveCount(3);

  const video = page.getByTestId("pill-item").nth(1);
  await expect(video).toContainText("vídeo");
  await expect(video).toContainText("20 min");
  await expect(video).toContainText("Engenharia de software");
  await expect(video).toContainText("Por que está aqui:");
  const open = video.getByRole("link", { name: "Abrir" });
  await expect(open).toHaveAttribute("href", "https://example.com/talk");
  await expect(open).toHaveAttribute("target", "_blank");
  await expect(open).toHaveAttribute("rel", "noopener noreferrer");
});

test("shows a friendly message when the pill is not ready", async ({ page, request }) => {
  await setMode(request, "missing");
  await page.goto("/");
  await expect(page.getByTestId("pill-empty")).toContainText(
    "A pílula de hoje ainda não está pronta.",
  );
  await setMode(request, "ready");
});

test("is installable: manifest and icons", async ({ request }) => {
  const response = await request.get("/manifest.webmanifest");
  expect(response.ok()).toBeTruthy();
  const manifest = await response.json();
  expect(manifest.display).toBe("standalone");
  expect(manifest.start_url).toBe("/");
  expect(manifest.lang).toBe("pt-BR");
  const sizes = manifest.icons.map((icon: { sizes: string }) => icon.sizes);
  expect(sizes).toEqual(expect.arrayContaining(["192x192", "512x512"]));
  for (const icon of manifest.icons) {
    const image = await request.get(icon.src);
    expect(image.ok()).toBeTruthy();
    expect(image.headers()["content-type"]).toContain("image/png");
  }
});

test("security headers are set", async ({ request }) => {
  const response = await request.get("/");
  const headers = response.headers();
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-powered-by"]).toBeUndefined();
});

test("opens the last pill offline after the first visit", async ({ page, context, request }) => {
  await setMode(request, "ready");
  await page.goto("/");
  await page.waitForFunction(async () => {
    const registration = await navigator.serviceWorker.getRegistration();
    return Boolean(registration?.active);
  });
  await page.reload(); // now controlled by the service worker, which caches the page
  await expect(page.getByTestId("pill-item")).toHaveCount(3);

  await context.setOffline(true);
  await page.reload();
  await expect(page.getByTestId("pill-total")).toHaveText("3 itens · 38 min");
  await context.setOffline(false);
});
