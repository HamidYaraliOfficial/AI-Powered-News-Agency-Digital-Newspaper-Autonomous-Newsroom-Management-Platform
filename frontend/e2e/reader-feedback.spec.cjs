const { test, expect } = require("@playwright/test");

const feedbackId = "e9c85d33-4f4d-4c62-9f2f-739d1db8ce30";
const trackingCode = "DF-7q9V4n8X2pL6sK3mR5tW1aB0cD9eF4gH8jK2mN6pQ1rS5uV0wX3yZ7a";
const privateEmail = "private-reader@example.test";
const confidentialNote = "CONFIDENTIAL-INTERNAL-REVIEW-NOTE-DO-NOT-EXPOSE";

function publicHistory(status = "received") {
  return [
    {
      status: "received",
      message: "درخواست شما با موفقیت ثبت شد و برای بررسی به تحریریه ارسال شد.",
      created_at: "2027-01-01T08:00:00Z",
    },
    ...(status !== "received" ? [{
      status,
      message: "درخواست شما به مسئول مربوط ارجاع شد و در حال بررسی است.",
      created_at: "2027-01-01T09:00:00Z",
    }] : []),
  ];
}

function adminCase(overrides = {}) {
  return {
    id: feedbackId,
    feedback_type: "correction",
    article_id: null,
    article_slug: "published-story",
    title: "اصلاح یک عدد در گزارش منتشرشده",
    message: "در پاراگراف دوم گزارش، عدد اعلام‌شده با سند رسمی منتشرشده مطابقت ندارد.",
    contact_email: privateEmail,
    status: "received",
    assigned_to_user_id: null,
    assigned_to_email: null,
    public_resolution: null,
    created_at: "2027-01-01T08:00:00Z",
    updated_at: "2027-01-01T08:00:00Z",
    resolved_at: null,
    history: [{
      id: "00000000-0000-4000-8000-000000000801",
      actor_user_id: null,
      event_type: "received",
      from_status: null,
      to_status: "received",
      public_message: "درخواست شما با موفقیت ثبت شد و برای بررسی به تحریریه ارسال شد.",
      internal_note: null,
      created_at: "2027-01-01T08:00:00Z",
    }],
    ...overrides,
  };
}

test("reader submits a correction request, gets a tracking code and sees only public tracking history", async ({ page }) => {
  const submitted = [];
  const tracked = [];
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/reader-feedback" && request.method() === "POST") {
      submitted.push(request.postDataJSON());
      await route.fulfill({
        status: 201,
        json: {
          tracking_code: trackingCode,
          status: "received",
          received_at: "2027-01-01T08:00:00Z",
          message: "درخواست شما ثبت شد. کد رهگیری را در جای امن نگه دارید؛ این کد فقط یک‌بار نمایش داده می‌شود.",
        },
      });
      return;
    }
    if (url.pathname === "/api/reader-feedback/track" && request.method() === "POST") {
      tracked.push(request.postDataJSON());
      await route.fulfill({
        status: 200,
        json: {
          feedback_type: "correction",
          article_slug: "published-story",
          status: "in_review",
          received_at: "2027-01-01T08:00:00Z",
          updated_at: "2027-01-01T09:00:00Z",
          public_resolution: null,
          history: [
            ...publicHistory("in_review"),
          ],
        },
      });
      return;
    }
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in reader feedback browser test" },
    });
  });

  await page.goto("/feedback");
  await expect(page.getByRole("heading", { name: "ارتباط با تحریریه" })).toBeVisible();

  await page.getByLabel("نوع درخواست").selectOption("correction");
  await page.getByLabel("پیوند خبر (اختیاری)").fill("published-story");
  await page.getByLabel("عنوان درخواست").fill("اصلاح یک عدد در گزارش منتشرشده");
  await page.getByLabel("شرح درخواست").fill(
    "در پاراگراف دوم گزارش، عدد اعلام‌شده با سند رسمی منتشرشده مطابقت ندارد و درخواست دارم آن را بررسی کنید.",
  );
  await page.getByLabel("ایمیل برای تماس (اختیاری)").fill(privateEmail);

  const submitButton = page.getByRole("button", { name: "ثبت و دریافت کد رهگیری" });
  await expect(submitButton).toBeDisabled();
  await page.getByLabel(/در صورت درج ایمیل، رضایت می‌دهم/).check();
  await expect(submitButton).toBeEnabled();
  await submitButton.click();

  await expect(page.getByText(trackingCode)).toBeVisible();
  expect(submitted).toEqual([{
    feedback_type: "correction",
    article_slug: "published-story",
    title: "اصلاح یک عدد در گزارش منتشرشده",
    message: "در پاراگراف دوم گزارش، عدد اعلام‌شده با سند رسمی منتشرشده مطابقت ندارد و درخواست دارم آن را بررسی کنید.",
    contact_email: privateEmail,
    contact_consent: true,
  }]);

  await page.getByRole("button", { name: "پیگیری همین درخواست" }).click();
  await page.getByLabel("کد رهگیری").fill(trackingCode);
  await page.getByRole("button", { name: "نمایش وضعیت" }).click();

  await expect(page.getByText("درخواست شما به مسئول مربوط ارجاع شد و در حال بررسی است.")).toBeVisible();
  await expect(page.getByText("در حال بررسی", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "مشاهدهٔ خبر مرتبط" })).toHaveAttribute("href", "/news/published-story");
  expect(tracked).toEqual([{ tracking_code: trackingCode }]);
  await expect(page.locator("body")).not.toContainText(privateEmail);
  await expect(page.locator("body")).not.toContainText(confidentialNote);
});

test("reader feedback portal rejects a missing tracking code without exposing case details", async ({ page }) => {
  let trackRequests = 0;
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/reader-feedback/track" && request.method() === "POST") {
      trackRequests += 1;
      await route.fulfill({
        status: 404,
        json: { detail: "Feedback tracking code was not found" },
      });
      return;
    }
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in reader feedback tracking test" },
    });
  });

  await page.goto("/feedback");
  await page.getByRole("button", { name: "پیگیری با کد رهگیری" }).click();
  const trackButton = page.getByRole("button", { name: "نمایش وضعیت" });
  await expect(trackButton).toBeDisabled();
  await page.getByLabel("کد رهگیری").fill("DF-invalid-but-long-enough-to-submit");
  await trackButton.click();

  await expect(page.getByRole("alert").filter({
    hasText: "کد رهگیری معتبر نیست یا پیدا نشد.",
  })).toBeVisible();
  expect(trackRequests).toBe(1);
  await expect(page.locator("body")).not.toContainText(privateEmail);
});

test("authorized editor assigns a feedback case and resolves it with public/internal separation", async ({ page }) => {
  let current = adminCase();
  const writes = [];

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-reader-feedback-admin-csrf",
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
          access_token: "playwright-feedback-manager-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000901",
            email: "feedback-editor@example.test",
            role: "editor_in_chief",
            is_active: true,
          },
        },
      });
      return;
    }
    if (url.pathname.startsWith("/api/reader-feedback?") && method === "GET") {
      await route.fulfill({ status: 200, json: { items: [current], total: 1, limit: 100, offset: 0 } });
      return;
    }
    if (url.pathname === "/api/reader-feedback/staff?query=" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: [{
          id: "00000000-0000-4000-8000-000000000902",
          email: "section-editor@example.test",
        }],
      });
      return;
    }
    if (url.pathname === "/api/reader-feedback/" + feedbackId && method === "PATCH") {
      const payload = request.postDataJSON();
      writes.push(payload);
      const nextStatus = payload.status ?? current.status;
      const event = {
        id: "00000000-0000-4000-8000-000000000811",
        actor_user_id: "00000000-0000-4000-8000-000000000901",
        event_type: nextStatus !== current.status ? "status_changed" : "updated",
        from_status: nextStatus !== current.status ? current.status : null,
        to_status: nextStatus !== current.status ? nextStatus : null,
        public_message: payload.public_message ?? null,
        internal_note: payload.internal_note ?? null,
        created_at: "2027-01-01T10:00:00Z",
      };
      current = adminCase({
        ...current,
        status: nextStatus,
        assigned_to_user_id: payload.assigned_to_user_id ?? current.assigned_to_user_id,
        assigned_to_email: payload.assigned_to_user_id
          ? "section-editor@example.test"
          : null,
        public_resolution: payload.public_resolution ?? current.public_resolution,
        resolved_at: nextStatus === "resolved" ? "2027-01-01T11:00:00Z" : null,
        updated_at: "2027-01-01T11:00:00Z",
        history: [...current.history, event],
      });
      await route.fulfill({ status: 200, json: current });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in reader feedback admin browser test" },
    });
  });

  await page.goto("/admin/feedback");
  await expect(page.getByRole("heading", { name: "صندوق اصلاحیه و شکایت خوانندگان" })).toBeVisible();
  await expect(page.getByText(privateEmail)).toBeVisible();
  await expect(page.getByText("شرح درخواست", { exact: true })).toHaveCount(0);

  await page.getByLabel("وضعیت پرونده").selectOption("in_review");
  await page.getByLabel("مسئول پرونده").selectOption("00000000-0000-4000-8000-000000000902");
  await page.getByLabel("پیام قابل مشاهده برای خواننده").fill("پرونده به دبیر سرویس مربوط ارجاع شد و بررسی مستندات آغاز شده است.");
  await page.getByLabel("یادداشت داخلی محرمانه").fill(confidentialNote);
  await page.getByRole("button", { name: "ذخیره و ثبت در تاریخچه" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "پرونده به‌روزرسانی شد و تغییرات در تاریخچه ثبت شدند.",
  })).toBeVisible();
  expect(writes[0]).toMatchObject({
    status: "in_review",
    assigned_to_user_id: "00000000-0000-4000-8000-000000000902",
    public_message: "پرونده به دبیر سرویس مربوط ارجاع شد و بررسی مستندات آغاز شده است.",
    internal_note: confidentialNote,
  });

  await page.getByLabel("وضعیت پرونده").selectOption("resolved");
  await page.getByLabel("نتیجهٔ نهایی قابل مشاهده برای خواننده").fill(
    "اصلاحیه بررسی و در نسخهٔ جدید خبر منتشر شد؛ توضیح شفاف در صفحهٔ خبر درج شده است.",
  );
  await page.getByRole("button", { name: "ذخیره و ثبت در تاریخچه" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "پرونده به‌روزرسانی شد و تغییرات در تاریخچه ثبت شدند.",
  })).toBeVisible();
  expect(writes[1]).toMatchObject({
    status: "resolved",
    assigned_to_user_id: "00000000-0000-4000-8000-000000000902",
    public_resolution: "اصلاحیه بررسی و در نسخهٔ جدید خبر منتشر شد؛ توضیح شفاف در صفحهٔ خبر درج شده است.",
  });
  await expect(page.locator("body")).toContainText("یادداشت داخلی:");
  await expect(page.locator("body")).toContainText(confidentialNote);
});
