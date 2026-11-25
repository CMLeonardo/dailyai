import { expect, test, type APIRequestContext } from "@playwright/test";

const STUB = process.env.STUB_URL ?? "http://e2e-stub:8080";

async function stub(request: APIRequestContext, path: string) {
  const response = await request.post(`${STUB}${path}`);
  expect(response.ok()).toBeTruthy();
}

test.beforeEach(async ({ request }) => {
  await stub(request, "/__reset");
  await stub(request, "/__mode/ready");
});

test("start, live timer, finish with topics and the streak goes up", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("streak-headline")).toContainText("Comece sua ofensiva hoje");
  await expect(page.getByTestId("streak-today")).toHaveText("Hoje: 0 de 15 min · faltam 15 min");

  await page.getByRole("button", { name: "Iniciar estudo" }).click();
  const timer = page.getByTestId("study-timer");
  await expect(timer).toContainText("Estudando há");
  await expect(timer).not.toContainText("00:00", { timeout: 3000 }); // it is ticking

  await page.getByRole("button", { name: "Finalizar estudo" }).click();
  await expect(page.getByText("O que você estudou?")).toBeVisible();
  const chip = page.getByRole("button", { name: "Agentes de IA" });
  await chip.click();
  await expect(chip).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Salvar" }).click();

  await expect(page.getByTestId("streak-headline")).toContainText("1 dia de ofensiva");
  await expect(page.getByTestId("streak-today")).toHaveText("Hoje: 20 min · dia garantido ✓");
  await expect(page.getByRole("button", { name: "Iniciar estudo" })).toBeVisible();

  await page.reload();
  await expect(page.getByTestId("streak-headline")).toContainText("1 dia de ofensiva");
});

test("an open session survives a reload and keeps counting", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Iniciar estudo" }).click();
  await expect(page.getByTestId("study-timer")).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("study-timer")).toBeVisible();
  await expect(page.getByRole("button", { name: "Finalizar estudo" })).toBeVisible();
});

test("tabs: Hoje and Painel", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Navegação principal" });
  await expect(nav.getByRole("link", { name: "Hoje" })).toHaveAttribute("aria-current", "page");

  await nav.getByRole("link", { name: "Painel" }).click();
  await expect(page).toHaveURL(/\/painel$/);
  await expect(nav.getByRole("link", { name: "Painel" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("panel-stats")).toContainText("Recorde");
  await expect(page.getByTestId("calendar").locator(".cell")).toHaveCount(84);
  await expect(page.getByTestId("bars").locator(".bar")).toHaveCount(14);
});

test("panel shows the session and lets the user fix an auto-closed one", async ({ page, request }) => {
  await stub(request, "/__autoclosed");
  await page.goto("/painel");
  const item = page.getByTestId("session-item").first();
  await expect(item).toContainText("240 min");
  await expect(item).toContainText("fechada automaticamente");

  await item.getByRole("button", { name: "Corrigir duração" }).click();
  await item.getByLabel("Minutos estudados").fill("45");
  await item.getByRole("button", { name: "Salvar" }).click();
  await expect(item).toContainText("45 min");
  await expect(item).toContainText("corrigida");
});

test("writes from another origin or without JSON are refused", async ({ request }) => {
  const evil = await request.post("/api/study/start", {
    headers: { origin: "https://evil.example", "content-type": "application/json" },
    data: {},
  });
  expect(evil.status()).toBe(403);

  const notJson = await request.post("/api/study/start", {
    headers: { origin: "http://localhost:3000", "content-type": "text/plain" },
    data: "{}",
  });
  expect(notJson.status()).toBe(403);

  const sameOrigin = await request.post("/api/study/start", {
    headers: { origin: "http://localhost:3000", "content-type": "application/json" },
    data: {},
  });
  expect([200, 201]).toContain(sameOrigin.status());
});
