import { expect, test, type Page } from "@playwright/test";

const SHOTS = "../docs/screenshots";

function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(e.message));
  return problems;
}

test("desktop: ten modules, shortcuts, both themes, no console errors", async ({ page }) => {
  const problems = watch(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.locator(".mod")).toHaveCount(10);
  await expect(page.locator("#m1 canvas").first()).toBeVisible();
  await expect(page.locator("#m4 .recharts-bar-rectangle").first()).toBeVisible();

  const refreshed = page.waitForResponse((r) => r.url().endsWith("/api/refresh"));
  await page.keyboard.press("r");
  expect((await refreshed).status()).toBe(200);
  await page.keyboard.press("5");
  await expect(page.locator("#m5")).toHaveClass(/active/);
  await expect(page.locator("#m5")).toBeInViewport();

  await page.keyboard.press("7");
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: `${SHOTS}/desktop-dark.png`, fullPage: true });
  await page.keyboard.press("t");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#m1 canvas").first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/desktop-light.png`, fullPage: true });
  expect(problems).toEqual([]);
});

test("mobile: one module per tab, nothing wider than the screen", async ({ page }) => {
  const problems = watch(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.locator(".mod:visible")).toHaveCount(1);
  await page.screenshot({ path: `${SHOTS}/mobile.png` });
  for (const tab of await page.locator(".tabs .btn").all()) {
    await tab.click();
    await expect(page.locator(".mod:visible")).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  }
  expect(problems).toEqual([]);
});
