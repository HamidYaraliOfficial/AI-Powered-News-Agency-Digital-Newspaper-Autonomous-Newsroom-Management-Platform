const { test, expect } = require("@playwright/test");

const reporterSlug = "e2e-public-reporter";
const privateEmail = "private-reporter-account@example.test";
const privateUserId = "00000000-0000-4000-8000-000000000999";

test("public journalist directory shows only approved public profile fields", async ({ page }) => {
  await page.goto("/journalists");

  await expect(page.getByRole("heading", { name: "خبرنگاران و نویسندگان" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "خبرنگار آزمایشی" })).toBeVisible();
  await expect(page.getByText("خبرنگار فناوری")).toBeVisible();
  await expect(page.getByText("فناوری · امنیت شبکه")).toBeVisible();
  await expect(page.getByText("۱ خبر منتشرشده")).toBeVisible();
  await expect(page.getByRole("link", { name: /خبرنگار آزمایشی/ })).toHaveAttribute(
    "href",
    "/journalists/" + reporterSlug,
  );

  const body = await page.locator("body").innerText();
  expect(body).not.toContain(privateEmail);
  expect(body).not.toContain(privateUserId);
  expect(body).not.toContain("password_hash");
});

test("public journalist profile shows published work and never exposes private account or draft data", async ({ page }) => {
  await page.goto("/journalists/" + reporterSlug);

  await expect(page.getByRole("heading", { name: "خبرنگار آزمایشی" })).toBeVisible();
  await expect(page.getByText("گزارشگر حوزهٔ فناوری، امنیت شبکه و زیرساخت‌های دیجیتال.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "آثار منتشرشده" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "گزارش آزمایشی چندرسانه‌ای" })).toBeVisible();
  await expect(page.getByText("خلاصهٔ نسخهٔ فعلی منتشرشده برای آزمون پروفایل خبرنگار.")).toBeVisible();
  await expect(page.getByRole("link", { name: "گزارش آزمایشی چندرسانه‌ای" })).toHaveAttribute(
    "href",
    "/news/e2e-media-gallery",
  );

  const body = await page.locator("body").innerText();
  expect(body).not.toContain(privateEmail);
  expect(body).not.toContain(privateUserId);
  expect(body).not.toContain("draft-only-secret-title");
  expect(body).not.toContain("password_hash");
});
