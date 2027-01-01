const { test, expect } = require("@playwright/test");

const deliveryId = "e9c85d33-4f4d-4c62-9f2f-739d1db8ce10";

function makeDigestResponse(hasUnknown = true) {
  return {
    status_counts: {
      pending: 0,
      sending: 0,
      sent: hasUnknown ? 4 : 5,
      failed: 0,
      delivery_unknown: hasUnknown ? 1 : 0,
      cancelled: 0,
    },
    delivery_unknown: hasUnknown
      ? [{
          id: deliveryId,
          period_key: "2026-12-31",
          notification_count: 7,
          attempt_count: 2,
          created_at: "2027-01-01T08:00:00Z",
          last_error_code: "smtp_outcome_unknown",
        }]
      : [],
  };
}

async function installOperationsApiMocks(page, expectedResolution) {
  let reviewed = false;
  let receivedReview = null;

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-csrf-token",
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
          access_token: "playwright-super-admin-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000001",
            email: "e2e-admin@example.test",
            role: "super_admin",
            is_active: true,
          },
        },
      });
      return;
    }

    if (url.pathname === "/api/auth/me/roles" && method === "GET") {
      await route.fulfill({ status: 200, json: ["super_admin"] });
      return;
    }

    if (url.pathname === "/api/admin/operations/workers" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: {
          redis_available: true,
          checked_at: "2027-01-01T08:00:00Z",
          workers: [
            {
              worker: "ai-worker",
              status: "idle",
              last_seen_at: "2027-01-01T07:59:58Z",
              age_seconds: 2,
            },
            {
              worker: "news-publisher",
              status: "busy",
              last_seen_at: "2027-01-01T07:59:59Z",
              age_seconds: 1,
            },
            {
              worker: "notification-digest-worker",
              status: "idle",
              last_seen_at: "2027-01-01T07:59:57Z",
              age_seconds: 3,
            },
          ],
        },
      });
      return;
    }

    if (url.pathname === "/api/admin/operations/notification-digests" && method === "GET") {
      await route.fulfill({ status: 200, json: makeDigestResponse(!reviewed) });
      return;
    }

    if (
      url.pathname === "/api/admin/operations/notification-digests/" + deliveryId + "/review"
      && method === "PATCH"
    ) {
      receivedReview = request.postDataJSON();
      if (receivedReview.resolution !== expectedResolution) {
        await route.fulfill({ status: 409, json: { detail: "Unexpected review resolution" } });
        return;
      }
      reviewed = true;
      await route.fulfill({
        status: 200,
        json: {
          id: deliveryId,
          period_key: "2026-12-31",
          status: expectedResolution === "confirmed_sent" ? "sent" : "failed",
          manual_resolution: expectedResolution,
          reviewed_at: "2027-01-01T08:01:00Z",
          next_attempt_at: expectedResolution === "confirmed_not_sent"
            ? "2027-01-01T08:01:00Z"
            : null,
          sent_at: expectedResolution === "confirmed_sent"
            ? "2027-01-01T08:01:00Z"
            : null,
        },
      });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in browser acceptance test" },
    });
  });

  return {
    getReview: () => receivedReview,
  };
}

test("super-admin confirms a digest was already accepted and does not request a retry", async ({ page }) => {
  const mock = await installOperationsApiMocks(page, "confirmed_sent");
  await page.goto("/admin/operations");

  await expect(page.getByRole("heading", { name: "پایش workerها و تحویل اعلان‌ها" })).toBeVisible();
  await expect(page.getByText("خلاصهٔ روزانهٔ اعلان‌ها")).toBeVisible();
  await expect(page.getByText("شناسهٔ تحویل:")).toBeVisible();

  const note = page.getByLabel("مستندات بررسی SMTP و دلیل تصمیم را ثبت کنید");
  await note.fill("Provider event log confirms the message was accepted and queued successfully.");

  await page.getByRole("button", { name: "ارسال قبلی تأیید شد" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "تحویل با بررسی انسانی به‌عنوان ارسال‌شده نهایی شد.",
  })).toBeVisible();
  await expect.poll(() => mock.getReview()).toMatchObject({
    resolution: "confirmed_sent",
  });
});

test("super-admin may queue one bounded retry only after confirming SMTP did not accept the email", async ({ page }) => {
  const mock = await installOperationsApiMocks(page, "confirmed_not_sent");
  await page.goto("/admin/operations");

  await expect(page.getByRole("heading", { name: "پایش workerها و تحویل اعلان‌ها" })).toBeVisible();
  const note = page.getByLabel("مستندات بررسی SMTP و دلیل تصمیم را ثبت کنید");
  await note.fill("Provider event log confirms no DATA acceptance and no queued message exists.");

  await page.getByRole("button", { name: "ارسال‌نشدن قطعی است؛ retry محدود" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "عدم ارسال تأیید شد و یک تلاش محدود در صف worker قرار گرفت.",
  })).toBeVisible();
  await expect.poll(() => mock.getReview()).toMatchObject({
    resolution: "confirmed_not_sent",
  });
});

test("review controls remain disabled until a meaningful audit reason is supplied", async ({ page }) => {
  await installOperationsApiMocks(page, "confirmed_sent");
  await page.goto("/admin/operations");

  await expect(page.getByRole("heading", { name: "پایش workerها و تحویل اعلان‌ها" })).toBeVisible();
  const confirmSent = page.getByRole("button", { name: "ارسال قبلی تأیید شد" });
  const confirmNotSent = page.getByRole("button", { name: "ارسال‌نشدن قطعی است؛ retry محدود" });
  await expect(confirmSent).toBeDisabled();
  await expect(confirmNotSent).toBeDisabled();

  await page.getByLabel("مستندات بررسی SMTP و دلیل تصمیم را ثبت کنید").fill("too short");
  await expect(confirmSent).toBeDisabled();
  await expect(confirmNotSent).toBeDisabled();
});
