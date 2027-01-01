const { test, expect } = require("@playwright/test");

test("published article renders an accessible gallery and labelled audio/video players", async ({ page }) => {
  await page.route("http://localhost:8000/api/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/news/e2e-media-gallery/comments") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        json: { items: [], total: 0, page: 1, page_size: 20 },
      });
      return;
    }
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      json: { detail: "Not authenticated in public media browser fixture" },
    });
  });

  await page.route("https://media.example.test/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith(".webp")) {
      await route.fulfill({
        status: 200,
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="640" height="360" fill="#ddd"/></svg>',
      });
      return;
    }
    if (url.pathname.endsWith(".mp4")) {
      await route.fulfill({ status: 200, contentType: "video/mp4", body: Buffer.alloc(0) });
      return;
    }
    if (url.pathname.endsWith(".mp3")) {
      await route.fulfill({ status: 200, contentType: "audio/mpeg", body: Buffer.alloc(0) });
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/pdf", body: Buffer.from("%PDF-1.4\n%%EOF") });
  });

  await page.goto("/news/e2e-media-gallery");

  await expect(page.getByRole("heading", { name: "گزارش آزمایشی چندرسانه‌ای" })).toBeVisible();

  const gallery = page.getByRole("region", { name: "گالری تصاویر خبر" });
  await expect(gallery).toBeVisible();
  await expect(gallery.getByText("تصویر 1 از 3")).toBeVisible();
  await expect(gallery.getByRole("img", { name: "نمای اصلی یک ساختمان تاریخی" })).toBeVisible();
  await expect(gallery.getByRole("button", { name: "تصویر قبلی" })).toBeDisabled();

  await gallery.getByRole("button", { name: "تصویر بعدی" }).click();
  await expect(gallery.getByText("تصویر 2 از 3")).toBeVisible();
  await expect(gallery.getByRole("img", { name: "جزئیات معماری در نمای نزدیک" })).toBeVisible();

  await gallery.focus();
  await page.keyboard.press("ArrowRight");
  await expect(gallery.getByText("تصویر 3 از 3")).toBeVisible();
  await expect(gallery.getByRole("img", { name: "نقشهٔ شماتیک محوطه" })).toBeVisible();
  await expect(gallery.getByRole("button", { name: "تصویر بعدی" })).toBeDisabled();

  await page.keyboard.press("Home");
  await expect(gallery.getByText("تصویر 1 از 3")).toBeVisible();
  await page.keyboard.press("End");
  await expect(gallery.getByText("تصویر 3 از 3")).toBeVisible();

  await expect(page.locator('video[aria-label="پخش ویدئو: گزارش ویدئویی"]')).toBeVisible();
  await expect(page.locator('audio[aria-label="پخش صوت: گزارش صوتی"]')).toBeVisible();
  await expect(page.getByRole("link", { name: "یادداشت تکمیلی" })).toBeVisible();
  await expect(page.getByText("نسخهٔ صوتی خبر.")).toBeVisible();
});
