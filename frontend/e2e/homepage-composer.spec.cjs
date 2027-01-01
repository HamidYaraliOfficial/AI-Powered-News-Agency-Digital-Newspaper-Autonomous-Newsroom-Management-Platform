const { test, expect } = require("@playwright/test");

const story = {
  id: "00000000-0000-4000-8000-000000000101",
  slug: "homepage-e2e-published-story",
  title: "خبر آزمایشی منتشرشده",
  subtitle: "زیرعنوان آزمایشی",
  summary: "خلاصهٔ خبر منتشرشده برای آزمون مرورگر.",
  category_id: null,
  published_at: "2027-01-01T07:00:00Z",
  version_number: 1,
};

function section(overrides = {}) {
  return {
    id: "00000000-0000-4000-8000-000000000201",
    section_key: "lead-story",
    title: "خبر اصلی",
    section_type: "lead",
    category_id: null,
    selected_article_ids: [story.id],
    selected_stories: [story],
    display_order: 10,
    story_limit: 1,
    is_visible: true,
    starts_at: null,
    ends_at: null,
    theme: "image-led",
    breaking_priority: "normal",
    created_at: "2027-01-01T06:00:00Z",
    updated_at: "2027-01-01T06:00:00Z",
    ...overrides,
  };
}

function layout(overrides = {}) {
  return {
    theme: "editorial",
    sections: [section()],
    ...overrides,
  };
}

async function installHomepageMocks(page, initialLayout = layout()) {
  let currentLayout = initialLayout;
  const writes = [];

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-homepage-csrf-token",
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
          access_token: "playwright-homepage-editor-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000301",
            email: "homepage-editor@example.test",
            role: "editor_in_chief",
            is_active: true,
          },
        },
      });
      return;
    }

    if (url.pathname === "/api/homepage/layout" && method === "GET") {
      await route.fulfill({ status: 200, json: currentLayout });
      return;
    }

    if (url.pathname === "/api/homepage/layout" && method === "PUT") {
      const payload = request.postDataJSON();
      writes.push(payload);
      currentLayout = {
        theme: payload.theme,
        sections: payload.sections.map((item, index) => section({
          ...item,
          id: item.id ?? ("00000000-0000-4000-8000-" + String(index + 401).padStart(12, "0")),
          selected_stories: item.selected_article_ids.includes(story.id) ? [story] : [],
          created_at: "2027-01-01T06:00:00Z",
          updated_at: "2027-01-01T08:00:00Z",
        })),
      };
      await route.fulfill({ status: 200, json: currentLayout });
      return;
    }

    if (url.pathname === "/api/news/categories" && method === "GET") {
      await route.fulfill({ status: 200, json: [] });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in homepage composer browser test" },
    });
  });

  return {
    getWrites: () => writes,
  };
}

test("editor-in-chief changes homepage theme, edits section visibility and saves the layout", async ({ page }) => {
  const mock = await installHomepageMocks(page);
  await page.goto("/admin/homepage");

  await expect(page.getByRole("heading", { name: "مدیریت صفحهٔ اصلی روزنامه" })).toBeVisible();

  await page.locator(".homepage-theme-control select").selectOption("magazine");
  const sectionCard = page.locator(".homepage-section-card").first();
  await sectionCard.getByLabel("عنوان بخش").fill("گزارش ویژهٔ امروز");
  await sectionCard.getByLabel("نمایش در صفحهٔ عمومی").uncheck();

  await page.getByRole("button", { name: "ذخیرهٔ چیدمان" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "چیدمان صفحهٔ اصلی ذخیره شد",
  })).toBeVisible();

  expect(mock.getWrites()).toHaveLength(1);
  expect(mock.getWrites()[0]).toMatchObject({
    theme: "magazine",
    sections: [{
      section_key: "lead-story",
      title: "گزارش ویژهٔ امروز",
      section_type: "lead",
      is_visible: false,
      selected_article_ids: [story.id],
      display_order: 10,
      story_limit: 1,
    }],
  });
});

test("homepage composer blocks an invalid section key before sending a write request", async ({ page }) => {
  const mock = await installHomepageMocks(page);
  await page.goto("/admin/homepage");

  await expect(page.getByRole("heading", { name: "مدیریت صفحهٔ اصلی روزنامه" })).toBeVisible();
  const sectionCard = page.locator(".homepage-section-card").first();
  await sectionCard.getByLabel("کلید URL / شناسه").fill("Invalid Section Key");

  await page.getByRole("button", { name: "ذخیرهٔ چیدمان" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "عنوان و کلید انگلیسی معتبر برای تمام بخش‌ها الزامی است",
  })).toBeVisible();
  expect(mock.getWrites()).toHaveLength(0);
});

test("homepage composer can add and persist a new section", async ({ page }) => {
  const mock = await installHomepageMocks(page, layout({ sections: [] }));
  await page.goto("/admin/homepage");

  await expect(page.getByRole("heading", { name: "مدیریت صفحهٔ اصلی روزنامه" })).toBeVisible();
  await page.getByRole("button", { name: "افزودن بخش جدید" }).click();

  const card = page.locator(".homepage-section-card").first();
  await card.getByLabel("عنوان بخش").fill("بخش تحلیل‌ها");
  await card.getByLabel("کلید URL / شناسه").fill("analysis-section");
  await card.getByLabel("نوع بخش").selectOption("custom");

  await page.getByRole("button", { name: "ذخیرهٔ چیدمان" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "چیدمان صفحهٔ اصلی ذخیره شد",
  })).toBeVisible();
  expect(mock.getWrites()).toHaveLength(1);
  expect(mock.getWrites()[0].sections).toHaveLength(1);
  expect(mock.getWrites()[0].sections[0]).toMatchObject({
    section_key: "analysis-section",
    title: "بخش تحلیل‌ها",
    section_type: "custom",
    selected_article_ids: [],
  });
});
