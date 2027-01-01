const { test, expect } = require("@playwright/test");

const itemId = "00000000-0000-4000-8000-000000000701";
const articleId = "00000000-0000-4000-8000-000000000601";
const internalNote = "INTERNAL-EDITORIAL-ONLY-BREAKING-NEWS-NOTE";

const story = {
  id: articleId,
  slug: "e2e-media-gallery",
  title: "گزارش آزمایشی چندرسانه‌ای",
  subtitle: "آزمون خبر فوری",
  summary: "نسخهٔ عمومی منتشرشده برای آزمون میز خبر فوری.",
  category_id: null,
  content_type: "news",
  tags: [],
  published_at: "2027-01-01T07:00:00Z",
  version_number: 1,
};

function adminItem(overrides = {}) {
  return {
    id: itemId,
    article_id: articleId,
    article_slug: story.slug,
    article_title: story.title,
    priority: "critical",
    is_active: true,
    starts_at: "2027-01-02T10:00:00Z",
    ends_at: "2027-01-02T12:00:00Z",
    internal_note: internalNote,
    created_at: "2027-01-01T08:00:00Z",
    updated_at: "2027-01-01T08:00:00Z",
    ...overrides,
  };
}

test("editor creates, reprioritizes, reviews history and deactivates a published breaking-news item", async ({ page }) => {
  let records = [];
  let events = [];
  const writes = [];

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-breaking-news-csrf",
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
        json: {
          access_token: "playwright-breaking-news-editor-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000901",
            email: "editor@example.test",
            role: "editor_in_chief",
            is_active: true,
          },
        },
      });
      return;
    }
    if (url.pathname === "/api/breaking-news/manage" && method === "GET") {
      await route.fulfill({ status: 200, json: records });
      return;
    }
    if (url.pathname === "/api/news/search" && method === "GET") {
      expect(url.searchParams.get("q")).toBe("گزارش آزمایشی");
      await route.fulfill({
        status: 200,
        json: { items: [story], total: 1, page: 1, page_size: 10, page_count: 1 },
      });
      return;
    }
    if (url.pathname === "/api/breaking-news" && method === "POST") {
      const payload = request.postDataJSON();
      writes.push({ action: "create", payload });
      records = [adminItem({
        priority: payload.priority,
        starts_at: payload.starts_at ?? "2027-01-01T08:00:00Z",
        ends_at: payload.ends_at,
        internal_note: payload.internal_note,
      }), ...records];
      events = [{
        id: "00000000-0000-4000-8000-000000000711",
        breaking_news_item_id: itemId,
        article_id: articleId,
        actor_user_id: "00000000-0000-4000-8000-000000000901",
        actor_email: "editor@example.test",
        event_type: "created",
        before_state: null,
        after_state: {
          priority: payload.priority,
          is_active: true,
          starts_at: payload.starts_at,
          ends_at: payload.ends_at,
        },
        reason: payload.internal_note,
        created_at: "2027-01-01T08:00:00Z",
      }];
      await route.fulfill({ status: 201, json: records[0] });
      return;
    }
    if (url.pathname === "/api/breaking-news/" + itemId + "/history" && method === "GET") {
      await route.fulfill({ status: 200, json: events });
      return;
    }
    if (url.pathname === "/api/breaking-news/" + itemId && method === "PATCH") {
      const payload = request.postDataJSON();
      writes.push({ action: "update", payload });
      const previous = records[0];
      records = [adminItem({ ...previous, ...payload, updated_at: "2027-01-01T09:00:00Z" })];
      events.push({
        id: "00000000-0000-4000-8000-000000000712",
        breaking_news_item_id: itemId,
        article_id: articleId,
        actor_user_id: "00000000-0000-4000-8000-000000000901",
        actor_email: "editor@example.test",
        event_type: "updated",
        before_state: { priority: previous.priority, is_active: previous.is_active },
        after_state: { priority: records[0].priority, is_active: records[0].is_active },
        reason: null,
        created_at: "2027-01-01T09:00:00Z",
      });
      await route.fulfill({ status: 200, json: records[0] });
      return;
    }
    if (url.pathname === "/api/breaking-news/" + itemId && method === "DELETE") {
      writes.push({ action: "deactivate" });
      records = [adminItem({ ...records[0], is_active: false, updated_at: "2027-01-01T10:00:00Z" })];
      events.push({
        id: "00000000-0000-4000-8000-000000000713",
        breaking_news_item_id: itemId,
        article_id: articleId,
        actor_user_id: "00000000-0000-4000-8000-000000000901",
        actor_email: "editor@example.test",
        event_type: "deactivated",
        before_state: { priority: records[0].priority, is_active: true },
        after_state: { priority: records[0].priority, is_active: false },
        reason: "Removed from the public ticker.",
        created_at: "2027-01-01T10:00:00Z",
      });
      await route.fulfill({ status: 200, json: records[0] });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in breaking-news browser test" },
    });
  });

  await page.goto("/admin/breaking-news");
  await expect(page.getByRole("heading", { name: "مدیریت اخبار فوری" })).toBeVisible();

  await page.getByPlaceholder("عبارت جست‌وجو در خبرهای منتشرشده").fill("گزارش آزمایشی");
  await page.getByRole("button", { name: "جست‌وجو" }).click();
  await page.getByRole("button", { name: /گزارش آزمایشی چندرسانه‌ای/ }).click();
  await page.getByLabel("اولویت").selectOption("critical");
  await page.getByLabel("شروع نمایش").fill("2027-01-02T10:00");
  await page.getByLabel("پایان نمایش").fill("2027-01-02T12:00");
  await page.getByLabel("یادداشت داخلی").fill(internalNote);
  await page.getByRole("button", { name: "ثبت و زمان‌بندی خبر فوری" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "خبر فوری زمان‌بندی و ثبت شد.",
  })).toBeVisible();
  await expect(page.getByText("فعال / زمان‌بندی‌شده")).toBeVisible();
  await expect(page.getByText("یادداشت: " + internalNote)).toBeVisible();

  expect(writes[0].action).toBe("create");
  expect(writes[0].payload.article_id).toBe(articleId);
  expect(writes[0].payload.priority).toBe("critical");
  expect(writes[0].payload.internal_note).toBe(internalNote);
  expect(Date.parse(writes[0].payload.starts_at)).toBe(Date.parse("2027-01-02T10:00:00Z"));
  expect(Date.parse(writes[0].payload.ends_at)).toBe(Date.parse("2027-01-02T12:00:00Z"));

  const row = page.locator(".breaking-admin-row").filter({ hasText: story.title });
  await row.getByRole("combobox").selectOption("important");
  await expect(page.getByRole("status").filter({
    hasText: "تنظیم خبر فوری به‌روزرسانی شد.",
  })).toBeVisible();
  expect(writes[1]).toEqual({ action: "update", payload: { priority: "important" } });

  await row.getByRole("button", { name: "تاریخچه" }).click();
  await expect(row.locator(".breaking-history[aria-label=\"تاریخچه تغییرات خبر فوری\"]")).toBeVisible();
  await expect(page.getByText("ثبت اولیه")).toBeVisible();
  await expect(page.getByText("ویرایش")).toBeVisible();

  await row.getByRole("button", { name: "غیرفعال‌سازی" }).click();
  await expect(page.getByRole("status").filter({
    hasText: "خبر از نوار عمومی خارج شد؛ سابقه آن حفظ شده است.",
  })).toBeVisible();
  await expect(page.getByText("غیرفعال", { exact: true })).toBeVisible();
  expect(writes[2]).toEqual({ action: "deactivate" });
});

test("public homepage displays the scheduled critical ticker without internal notes or history", async ({ page }) => {
  await page.goto("/");
  const ticker = page.locator(".breaking-line");
  await expect(ticker).toHaveAttribute("data-priority", "critical");
  await expect(ticker.getByText("بحرانی")).toBeVisible();
  await expect(ticker.getByRole("link", { name: "هشدار عمومی دربارهٔ زیرساخت حیاتی" })).toHaveAttribute(
    "href",
    "/news/e2e-media-gallery",
  );
  const body = await page.locator("body").innerText();
  expect(body).not.toContain("INTERNAL-EDITORIAL-ONLY-BREAKING-NEWS-NOTE");
  expect(body).not.toContain("actor_email");
  expect(body).not.toContain("before_state");
});
