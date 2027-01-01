const { test, expect } = require("@playwright/test");

test("reader can opt in and out of the daily digest without changing in-app alert preferences", async ({ page }) => {
  let preferences = {
    assignment_notifications: true,
    feedback_notifications: true,
    message_notifications: true,
    breaking_news_notifications: true,
    comment_notifications: true,
    daily_digest_notifications: false,
    updated_at: "2027-01-01T08:00:00Z",
  };
  const writes = [];

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-notification-preferences-csrf",
    domain: "localhost",
    path: "/",
    httpOnly: false,
    secure: false,
    sameSite: "Lax",
  }]);

  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();

    if (url.pathname === "/api/auth/refresh" && method === "POST") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        json: {
          access_token: "playwright-reader-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000022",
            email: "e2e-reader@example.test",
            role: "reader",
            is_active: true,
          },
        },
      });
      return;
    }

    if (url.pathname === "/api/notifications/preferences" && method === "GET") {
      await route.fulfill({ status: 200, json: preferences });
      return;
    }

    if (url.pathname === "/api/notifications/preferences" && method === "PUT") {
      const payload = request.postDataJSON();
      writes.push(payload);
      preferences = {
        ...preferences,
        ...payload,
        updated_at: "2027-01-01T08:05:00Z",
      };
      await route.fulfill({ status: 200, json: preferences });
      return;
    }

    if (url.pathname === "/api/notifications" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: { items: [], unread_count: 0, limit: 100, offset: 0 },
      });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in notification preference browser test" },
    });
  });

  await page.goto("/account/notifications");
  await expect(page.getByRole("heading", { name: "تنظیمات اعلان" })).toBeVisible();

  const digestToggle = page.getByLabel(/دریافت خلاصهٔ روزانهٔ اعلان‌های خوانده‌نشده/);
  await expect(digestToggle).not.toBeChecked();

  await digestToggle.check();
  await page.getByRole("button", { name: "ذخیرهٔ ترجیحات" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ترجیحات اعلان ذخیره شد." })).toBeVisible();

  expect(writes).toHaveLength(1);
  expect(writes[0]).toMatchObject({
    daily_digest_notifications: true,
    assignment_notifications: true,
    message_notifications: true,
  });

  await digestToggle.uncheck();
  await page.getByRole("button", { name: "ذخیرهٔ ترجیحات" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ترجیحات اعلان ذخیره شد." })).toBeVisible();

  expect(writes).toHaveLength(2);
  expect(writes[1]).toMatchObject({
    daily_digest_notifications: false,
    assignment_notifications: true,
    message_notifications: true,
  });
});
