const { test, expect } = require("@playwright/test");

const readerId = "00000000-0000-4000-8000-000000000022";
const storySlug = "e2e-media-gallery";
const story = {
  id: "00000000-0000-4000-8000-000000000601",
  slug: storySlug,
  title: "گزارش آزمایشی چندرسانه‌ای",
  subtitle: "زیرعنوان آزمایشی",
  summary: "خلاصهٔ خبر برای آزمون فهرست مطالعه.",
  category_id: null,
  published_at: "2027-01-01T07:00:00Z",
  version_number: 1,
  saved_at: "2027-01-01T08:00:00Z",
};

async function addCsrfCookie(page, value = "reader-newsletter-e2e-csrf") {
  await page.context().addCookies([{
    name: "csrf_token",
    value,
    domain: "localhost",
    path: "/",
    httpOnly: false,
    secure: false,
    sameSite: "Lax",
  }]);
}

test("reader registration exposes resend verification and the verification link completes", async ({ page }) => {
  const calls = { register: [], login: [], resend: [], verify: [] };
  await addCsrfCookie(page);

  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();

    if (url.pathname === "/api/auth/refresh" && method === "POST") {
      await route.fulfill({ status: 401, json: { detail: "No active session" } });
      return;
    }
    if (url.pathname === "/api/auth/register" && method === "POST") {
      const payload = request.postDataJSON();
      calls.register.push(payload);
      await route.fulfill({
        status: 201,
        json: {
          id: readerId,
          email: payload.email,
          role: "reader",
          is_active: true,
          email_verified: false,
        },
      });
      return;
    }
    if (url.pathname === "/api/auth/login" && method === "POST") {
      calls.login.push(request.postDataJSON());
      await route.fulfill({
        status: 403,
        json: { detail: "Email verification required before login" },
      });
      return;
    }
    if (url.pathname === "/api/auth/verification/resend" && method === "POST") {
      calls.resend.push(request.postDataJSON());
      await route.fulfill({
        status: 200,
        json: { message: "If the account requires verification, a message will be sent." },
      });
      return;
    }
    if (url.pathname === "/api/auth/verify-email" && method === "POST") {
      calls.verify.push(request.postDataJSON());
      await route.fulfill({
        status: 200,
        json: { message: "Email address verified successfully." },
      });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in reader registration browser test" },
    });
  });

  await page.goto("/login");
  await page.getByRole("button", { name: "عضویت" }).click();
  await page.getByLabel("ایمیل").fill("new-reader@example.test");
  await page.getByLabel("گذرواژه").fill("a-strong-reader-password-2027");
  await page.getByRole("button", { name: "ایجاد حساب" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "برای ورود ابتدا باید نشانی ایمیل خود را تأیید کنید.",
  })).toBeVisible();

  const resendButton = page.getByRole("button", { name: "ارسال مجدد ایمیل تأیید" });
  await expect(resendButton).toBeVisible();
  await resendButton.click();
  await expect(page.getByRole("status").filter({
    hasText: "If the account requires verification",
  })).toBeVisible();

  expect(calls.register).toEqual([{
    email: "new-reader@example.test",
    password: "a-strong-reader-password-2027",
  }]);
  expect(calls.login).toHaveLength(1);
  expect(calls.resend).toEqual([{ email: "new-reader@example.test" }]);

  await page.goto("/verify-email?token=one-time-reader-verification-token");
  await expect(page.getByRole("status").filter({
    hasText: "Email address verified successfully.",
  })).toBeVisible();
  await expect(page.getByRole("link", { name: "ورود به حساب" })).toBeVisible();
  expect(calls.verify).toEqual([{ token: "one-time-reader-verification-token" }]);
});

test("reader can bookmark a published story and remove it from the private reading list", async ({ page }) => {
  let saved = false;
  const bookmarkWrites = [];

  await addCsrfCookie(page, "reader-bookmarks-e2e-csrf");
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();

    if (url.pathname === "/api/auth/refresh" && method === "POST") {
      await route.fulfill({
        status: 200,
        json: {
          access_token: "playwright-reader-bookmark-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: readerId,
            email: "bookmark-reader@example.test",
            role: "reader",
            is_active: true,
            email_verified: true,
          },
        },
      });
      return;
    }

    if (url.pathname === "/api/account/saved-news/" + storySlug + "/status" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          saved,
          saved_at: saved ? story.saved_at : null,
          message: saved ? "این خبر در فهرست مطالعه شماست." : "این خبر هنوز ذخیره نشده است.",
        },
      });
      return;
    }

    if (url.pathname === "/api/account/saved-news/" + storySlug && method === "POST") {
      saved = true;
      bookmarkWrites.push({ method, slug: storySlug });
      await route.fulfill({
        status: 200,
        json: { saved: true, saved_at: story.saved_at, message: "خبر به فهرست مطالعه اضافه شد." },
      });
      return;
    }

    if (url.pathname === "/api/account/saved-news/" + storySlug && method === "DELETE") {
      saved = false;
      bookmarkWrites.push({ method, slug: storySlug });
      await route.fulfill({
        status: 200,
        json: { saved: false, saved_at: null, message: "خبر از فهرست مطالعه حذف شد." },
      });
      return;
    }

    if (url.pathname === "/api/account/saved-news" && method === "GET") {
      await route.fulfill({ status: 200, json: saved ? [story] : [] });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in bookmark browser test" },
    });
  });

  await page.goto("/news/" + storySlug);
  const saveButton = page.getByRole("button", { name: "☆ ذخیره برای مطالعه" });
  await expect(saveButton).toBeVisible();
  await saveButton.click();
  await expect(page.getByRole("button", { name: "★ ذخیره‌شده" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("status").filter({ hasText: "خبر به فهرست مطالعه اضافه شد." })).toBeVisible();

  await page.goto("/account/saved");
  await expect(page.getByRole("heading", { name: "خبرهای ذخیره‌شده" })).toBeVisible();
  await expect(page.getByRole("heading", { name: story.title })).toBeVisible();
  await page.getByRole("button", { name: "حذف از فهرست" }).click();
  await expect(page.getByRole("status").filter({ hasText: "خبر از فهرست مطالعه حذف شد." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "هنوز خبری ذخیره نکرده‌اید" })).toBeVisible();

  expect(bookmarkWrites).toEqual([
    { method: "POST", slug: storySlug },
    { method: "DELETE", slug: storySlug },
  ]);
});

test("newsletter signup requires explicit consent and reports the double-opt-in response", async ({ page }) => {
  const subscriptions = [];
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/newsletter/subscribe" && request.method() === "POST") {
      const payload = request.postDataJSON();
      subscriptions.push(payload);
      await route.fulfill({
        status: 202,
        json: {
          message: "If the address can be subscribed, an email with confirmation instructions will be sent.",
        },
      });
      return;
    }
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in newsletter signup browser test" },
    });
  });

  await page.goto("/newsletter");
  await expect(page.getByRole("heading", { name: "خبرهای مهم را مستقیم دریافت کنید" })).toBeVisible();

  const submit = page.getByRole("button", { name: "ارسال لینک تأیید" });
  await expect(submit).toBeDisabled();
  await page.getByLabel("نشانی ایمیل").fill("newsletter-reader@example.test");
  const consent = page.getByLabel(/رضایت می‌دهم خبرنامهٔ دیدبان/);
  await consent.check();
  await expect(submit).toBeEnabled();
  await submit.click();

  await expect(page.getByRole("status").filter({
    hasText: "If the address can be subscribed",
  })).toBeVisible();
  expect(subscriptions).toEqual([{
    email: "newsletter-reader@example.test",
    consent: true,
  }]);
});

test("newsletter confirmation and unsubscribe links are single-action browser flows", async ({ page }) => {
  const tokenActions = [];
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/newsletter/confirm" && request.method() === "POST") {
      tokenActions.push({ action: "confirm", payload: request.postDataJSON() });
      await route.fulfill({
        status: 200,
        json: { message: "Your newsletter subscription is confirmed." },
      });
      return;
    }
    if (url.pathname === "/api/newsletter/unsubscribe" && request.method() === "POST") {
      tokenActions.push({ action: "unsubscribe", payload: request.postDataJSON() });
      await route.fulfill({
        status: 200,
        json: { message: "Your newsletter subscription has been cancelled." },
      });
      return;
    }
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in newsletter token browser test" },
    });
  });

  await page.goto("/newsletter/confirm?token=single-use-confirm-token");
  await page.getByRole("button", { name: "تأیید عضویت" }).click();
  await expect(page.getByRole("status").filter({
    hasText: "Your newsletter subscription is confirmed.",
  })).toBeVisible();
  await expect(page.getByRole("button", { name: "تأیید عضویت" })).toHaveCount(0);

  await page.goto("/newsletter/unsubscribe?token=single-use-unsubscribe-token");
  await page.getByRole("button", { name: "لغو اشتراک" }).click();
  await expect(page.getByRole("status").filter({
    hasText: "Your newsletter subscription has been cancelled.",
  })).toBeVisible();
  await expect(page.getByRole("button", { name: "لغو اشتراک" })).toHaveCount(0);

  expect(tokenActions).toEqual([
    { action: "confirm", payload: { token: "single-use-confirm-token" } },
    { action: "unsubscribe", payload: { token: "single-use-unsubscribe-token" } },
  ]);
});
