const { test, expect } = require("@playwright/test");

const invitationId = "e9c85d33-4f4d-4c62-9f2f-739d1db8ce20";
const rawToken = "one-time-staff-invitation-token-that-is-long-enough-2027";

function invitation(overrides = {}) {
  return {
    id: invitationId,
    email: "new.reporter@example.test",
    role_slug: "reporter",
    created_by_user_id: "00000000-0000-4000-8000-000000000001",
    accepted_by_user_id: null,
    created_at: "2027-01-01T08:00:00Z",
    expires_at: "2099-01-01T08:00:00Z",
    accepted_at: null,
    revoked_at: null,
    revoke_reason: null,
    delivery_status: "sent",
    delivery_updated_at: "2027-01-01T08:00:01Z",
    ...overrides,
  };
}

async function installAdminInvitationMocks(page) {
  let records = [];
  let createdPayload = null;
  let revokedPayload = null;

  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-staff-invitations-csrf",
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
          access_token: "playwright-super-admin-invitation-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "00000000-0000-4000-8000-000000000001",
            email: "admin@example.test",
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
    if (url.pathname === "/api/admin/staff-invitations" && method === "GET") {
      await route.fulfill({ status: 200, json: records });
      return;
    }
    if (url.pathname === "/api/admin/staff-invitations" && method === "POST") {
      createdPayload = request.postDataJSON();
      records = [invitation({
        email: createdPayload.email,
        role_slug: createdPayload.role_slug,
        expires_at: "2099-01-01T08:00:00Z",
      }), ...records];
      // The response intentionally has no raw invitation token.
      await route.fulfill({ status: 201, json: records[0] });
      return;
    }
    if (
      url.pathname === "/api/admin/staff-invitations/" + invitationId + "/revoke"
      && method === "POST"
    ) {
      revokedPayload = request.postDataJSON();
      records = records.map((item) => item.id === invitationId
        ? invitation({
            ...item,
            revoked_at: "2027-01-01T08:30:00Z",
            revoke_reason: revokedPayload.reason,
          })
        : item);
      await route.fulfill({ status: 200, json: records[0] });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in staff invitation browser test" },
    });
  });

  return {
    getCreatedPayload: () => createdPayload,
    getRevokedPayload: () => revokedPayload,
  };
}

test("super-admin creates and revokes a staff invitation without exposing the raw token", async ({ page }) => {
  const mock = await installAdminInvitationMocks(page);
  await page.goto("/admin/staff-invitations");

  await expect(page.getByRole("heading", { name: "دعوت و عضویت کارکنان تحریریه" })).toBeVisible();
  await page.getByLabel("ایمیل سازمانی/کارکنان").fill("New.Reporter@Example.Test");
  await page.getByLabel("نقش مورد دعوت").selectOption("fact_checker");
  await page.getByLabel("اعتبار دعوت‌نامه").selectOption("14");
  await page.getByRole("button", { name: "ارسال دعوت‌نامه" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "دعوت‌نامه با موفقیت ارسال شد.",
  })).toBeVisible();
  await expect(page.getByText("new.reporter@example.test")).toBeVisible();
  await expect(page.getByText("ارسال موفق")).toBeVisible();
  expect(mock.getCreatedPayload()).toEqual({
    email: "new.reporter@example.test",
    role_slug: "fact_checker",
    expires_in_days: 14,
  });
  await expect(page.locator("body")).not.toContainText(rawToken);

  await page.getByRole("button", { name: "لغو دعوت‌نامه" }).click();
  await page.getByLabel("دلیل لغو دعوت").fill(
    "The editor confirmed that this newsroom invitation is no longer required.",
  );
  await page.getByRole("button", { name: "تأیید لغو" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "دعوت‌نامه لغو شد؛ لینک قبلی دیگر قابل استفاده نیست.",
  })).toBeVisible();
  await expect(page.getByText(/دلیل لغو: The editor confirmed/)).toBeVisible();
  expect(mock.getRevokedPayload()).toEqual({
    reason: "The editor confirmed that this newsroom invitation is no longer required.",
  });
  await expect(page.locator("body")).not.toContainText(rawToken);
});

test("staff invitation acceptance validates matching passwords and creates no browser session automatically", async ({ page }) => {
  const acceptedRequests = [];
  await page.route("http://localhost:8000/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/api/auth/staff-invitations/accept" && request.method() === "POST") {
      const payload = request.postDataJSON();
      acceptedRequests.push(payload);
      await route.fulfill({
        status: 201,
        json: {
          id: "00000000-0000-4000-8000-000000000077",
          email: "invited.reporter@example.test",
          role: "reporter",
          is_active: true,
          email_verified: true,
        },
      });
      return;
    }
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in staff invite acceptance browser test" },
    });
  });

  await page.goto("/staff-invite?token=" + encodeURIComponent(rawToken));
  await expect(page.getByRole("heading", { name: "پذیرش دعوت‌نامهٔ تحریریه" })).toBeVisible();

  await page.getByLabel("گذرواژهٔ جدید").fill("a-strong-staff-password-2027");
  await page.getByLabel("تکرار گذرواژه").fill("a-different-staff-password-2027");
  await page.getByRole("button", { name: "تأیید و ایجاد حساب" }).click();

  await expect(page.getByRole("alert").filter({
    hasText: "تکرار گذرواژه با گذرواژه یکسان نیست.",
  })).toBeVisible();
  expect(acceptedRequests).toHaveLength(0);

  await page.getByLabel("تکرار گذرواژه").fill("a-strong-staff-password-2027");
  await page.getByRole("button", { name: "تأیید و ایجاد حساب" }).click();

  await expect(page.getByRole("heading", { name: "عضویت تحریریه فعال شد" })).toBeVisible();
  await expect(page.getByText("invited.reporter@example.test")).toBeVisible();
  await expect(page.getByText("نقش: reporter")).toBeVisible();
  await expect(page.getByRole("link", { name: "ورود به حساب" })).toHaveAttribute("href", "/login");
  expect(acceptedRequests).toEqual([{
    token: rawToken,
    password: "a-strong-staff-password-2027",
  }]);
  await expect(page.locator("body")).not.toContainText("access_token");
});
