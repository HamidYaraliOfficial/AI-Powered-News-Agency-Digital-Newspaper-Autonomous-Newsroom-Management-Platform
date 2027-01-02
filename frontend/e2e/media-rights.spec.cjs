const { test, expect } = require("@playwright/test");

const assetId = "00000000-0000-4000-8000-000000000841";
const adminUserId = "00000000-0000-4000-8000-000000000842";
const privateReviewNote = "INTERNAL-RIGHTS-REVIEW-EVIDENCE-NOTE";

function mediaAsset(overrides = {}) {
  return {
    id: assetId,
    title: "تصویر معماری مجاز",
    media_type: "image",
    storage_url: "https://cdn.example.test/rights-controlled-photo.webp",
    origin_url: "https://source.example.test/original-photo",
    upload_source: "external",
    storage_key: null,
    original_filename: null,
    detected_mime_type: null,
    sha256_digest: null,
    file_size_bytes: null,
    scan_status: "not_applicable",
    scan_engine: null,
    scanned_at: null,
    creator_name: "عکاس نمونه",
    rights_holder: "خبرگزاری نمونه",
    license_code: "cc_by_4_0",
    license_url: "https://creativecommons.org/licenses/by/4.0/",
    permitted_uses: ["web"],
    publication_restrictions: "برش گمراه‌کننده و استفادهٔ تبلیغاتی مجاز نیست.",
    required_attribution: "Photo: عکاس نمونه / خبرگزاری نمونه, CC BY 4.0",
    evidence_url: "https://source.example.test/permission-record",
    rights_status: "pending",
    rights_expires_at: null,
    rights_verified_at: null,
    rights_review_note: null,
    reviewed_by_user_id: null,
    is_active: true,
    created_at: "2027-01-01T08:00:00Z",
    attachments: [],
    history: [{
      id: "00000000-0000-4000-8000-000000000851",
      actor_user_id: adminUserId,
      event_type: "created",
      from_status: null,
      to_status: "pending",
      note: null,
      changed_fields: ["all_rights_metadata"],
      created_at: "2027-01-01T08:00:00Z",
    }],
    ...overrides,
  };
}

async function setupMediaManager(page, { canReview = true } = {}) {
  let records = [];
  const writes = [];
  await page.context().addCookies([{
    name: "csrf_token",
    value: "e2e-media-rights-csrf",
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
          access_token: canReview
            ? "playwright-media-rights-reviewer-token"
            : "playwright-media-rights-manager-token",
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: adminUserId,
            email: canReview ? "legal-reviewer@example.test" : "media-manager@example.test",
            role: canReview ? "editor_in_chief" : "section_editor",
            is_active: true,
          },
        },
      });
      return;
    }

    if (url.pathname === "/api/media-assets" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: { items: records, total: records.length, limit: 100, offset: 0 },
      });
      return;
    }

    if (url.pathname === "/api/media-assets" && method === "POST") {
      const payload = request.postDataJSON();
      writes.push({ action: "create", payload });
      records = [mediaAsset({
        title: payload.title,
        media_type: payload.media_type,
        storage_url: payload.storage_url,
        origin_url: payload.origin_url,
        creator_name: payload.creator_name,
        rights_holder: payload.rights_holder,
        license_code: payload.license_code,
        license_url: payload.license_url,
        permitted_uses: payload.permitted_uses,
        publication_restrictions: payload.publication_restrictions,
        required_attribution: payload.required_attribution,
        evidence_url: payload.evidence_url,
      }), ...records];
      await route.fulfill({ status: 201, json: records[0] });
      return;
    }

    if (url.pathname === "/api/media-assets/" + assetId + "/review" && method === "POST") {
      const payload = request.postDataJSON();
      writes.push({ action: "review", payload });
      if (!canReview) {
        await route.fulfill({
          status: 403,
          json: { detail: "Required permission media.review is missing" },
        });
        return;
      }
      const previous = records[0] ?? mediaAsset();
      const cleared = payload.decision === "cleared";
      records = [mediaAsset({
        ...previous,
        rights_status: payload.decision,
        rights_verified_at: cleared ? "2027-01-01T09:00:00Z" : null,
        reviewed_by_user_id: adminUserId,
        rights_review_note: payload.note,
        history: [
          ...previous.history,
          {
            id: "00000000-0000-4000-8000-000000000852",
            actor_user_id: adminUserId,
            event_type: "rights_reviewed",
            from_status: previous.rights_status,
            to_status: payload.decision,
            note: payload.note,
            changed_fields: [],
            created_at: "2027-01-01T09:00:00Z",
          },
        ],
      })];
      await route.fulfill({ status: 200, json: records[0] });
      return;
    }

    if (url.pathname === "/api/media-assets/" + assetId && method === "DELETE") {
      writes.push({ action: "deactivate" });
      const previous = records[0] ?? mediaAsset();
      records = [mediaAsset({
        ...previous,
        is_active: false,
        history: [
          ...previous.history,
          {
            id: "00000000-0000-4000-8000-000000000853",
            actor_user_id: adminUserId,
            event_type: "deactivated",
            from_status: previous.rights_status,
            to_status: previous.rights_status,
            note: null,
            changed_fields: [],
            created_at: "2027-01-01T10:00:00Z",
          },
        ],
      })];
      await route.fulfill({ status: 200, json: records[0] });
      return;
    }

    await route.fulfill({
      status: 404,
      contentType: "application/json",
      json: { detail: "Unmocked API route in media rights browser test" },
    });
  });

  return { writes };
}

test("media manager registers provenance and licence, independent reviewer clears rights, and the item can be deactivated", async ({ page }) => {
  const { writes } = await setupMediaManager(page, { canReview: true });
  await page.goto("/admin/media-rights");

  await expect(page.getByRole("heading", { name: "کتابخانهٔ رسانه و حقوق انتشار" })).toBeVisible();

  await page.getByLabel("عنوان دارایی").fill("تصویر معماری مجاز");
  await page.getByLabel("نوع رسانه").selectOption("image");
  await page.getByLabel("یا آدرس فایل HTTPS (برای منبع/مخزن خارجی)").fill(
    "https://cdn.example.test/rights-controlled-photo.webp",
  );
  await page.getByLabel("آدرس منبع اصلی").fill("https://source.example.test/original-photo");
  await page.getByLabel("نام خالق / عکاس").fill("عکاس نمونه");
  await page.getByLabel("صاحب حق نشر").fill("خبرگزاری نمونه");
  await page.getByLabel("نوع مجوز").selectOption("cc_by_4_0");
  await page.getByLabel("نشانی متن مجوز").fill("https://creativecommons.org/licenses/by/4.0/");
  await page.getByLabel("نشانی مدرک اجازه / منبع").fill("https://source.example.test/permission-record");
  await page.getByLabel("متن انتساب اجباری").fill(
    "Photo: عکاس نمونه / خبرگزاری نمونه, CC BY 4.0",
  );
  await page.getByLabel("محدودیت‌های انتشار").fill(
    "برش گمراه‌کننده و استفادهٔ تبلیغاتی مجاز نیست.",
  );
  await expect(page.getByRole("checkbox", { name: "وب‌سایت" })).toBeChecked();
  await page.getByRole("button", { name: "ثبت دارایی و ارسال برای بررسی" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "دارایی ثبت شد و تا زمان بررسی مستقل حقوق در وضعیت «در انتظار» باقی می‌ماند.",
  })).toBeVisible();
  await expect(page.getByRole("heading", { name: "تصویر معماری مجاز" })).toBeVisible();
  await expect(page.locator(".media-rights-item .media-rights-status").filter({ hasText: "در انتظار بررسی" })).toBeVisible();

  expect(writes[0]).toMatchObject({
    action: "create",
    payload: {
      title: "تصویر معماری مجاز",
      media_type: "image",
      storage_url: "https://cdn.example.test/rights-controlled-photo.webp",
      origin_url: "https://source.example.test/original-photo",
      creator_name: "عکاس نمونه",
      rights_holder: "خبرگزاری نمونه",
      license_code: "cc_by_4_0",
      permitted_uses: ["web"],
      evidence_url: "https://source.example.test/permission-record",
      required_attribution: "Photo: عکاس نمونه / خبرگزاری نمونه, CC BY 4.0",
    },
  });
  expect(writes[0].payload).not.toHaveProperty("password");
  expect(writes[0].payload.storage_url).toMatch(/^https:\/\//);

  await page.getByLabel("تصمیم").selectOption("cleared");
  await page.getByLabel("یادداشت مستند بازبینی").fill(
    "Licence evidence and attribution were reviewed; web use is permitted only within the recorded scope.",
  );
  await page.getByRole("button", { name: "ثبت تصمیم حقوق" }).click();

  await expect(page.getByRole("status").filter({
    hasText: "تصمیم حقوقی ثبت شد و در تاریخچهٔ ممیزی دارایی قرار گرفت.",
  })).toBeVisible();
  await expect(page.locator(".media-rights-item .media-rights-status").filter({ hasText: "تأییدشده" })).toBeVisible();
  await expect(page.getByText("تاریخچهٔ حقوق و تغییرات")).toBeVisible();
  expect(writes[1]).toEqual({
    action: "review",
    payload: {
      decision: "cleared",
      note: "Licence evidence and attribution were reviewed; web use is permitted only within the recorded scope.",
    },
  });

  await page.getByRole("button", { name: "غیرفعال‌سازی دارایی" }).click();
  await expect(page.getByRole("status").filter({
    hasText: "دارایی غیرفعال شد و دیگر در خروجی عمومی نمایش داده نمی‌شود.",
  })).toBeVisible();
  await expect(page.getByText("تاریخچهٔ حقوق و تغییرات")).toBeVisible();
  expect(writes[2]).toEqual({ action: "deactivate" });
});

test("media manager without media.review cannot clear rights", async ({ page }) => {
  const { writes } = await setupMediaManager(page, { canReview: false });
  await page.goto("/admin/media-rights");

  await page.getByLabel("عنوان دارایی").fill("دارایی نیازمند بازبینی مستقل");
  await page.getByLabel("نوع رسانه").selectOption("image");
  await page.getByLabel("یا آدرس فایل HTTPS (برای منبع/مخزن خارجی)").fill(
    "https://cdn.example.test/pending-only.webp",
  );
  await page.getByLabel("آدرس منبع اصلی").fill("https://source.example.test/pending-only");
  await page.getByLabel("نام خالق / عکاس").fill("خالق رسانه");
  await page.getByLabel("صاحب حق نشر").fill("صاحب حق رسانه");
  await page.getByLabel("نوع مجوز").selectOption("cc0");
  await page.getByLabel("نشانی مدرک اجازه / منبع").fill("https://source.example.test/cc0-evidence");
  await page.getByLabel("متن انتساب اجباری").fill("CC0; no attribution required.");
  await page.getByRole("button", { name: "ثبت دارایی و ارسال برای بررسی" }).click();
  await expect(page.locator(".media-rights-item .media-rights-status").filter({ hasText: "در انتظار بررسی" })).toBeVisible();

  await page.getByLabel("تصمیم").selectOption("cleared");
  await page.getByRole("button", { name: "ثبت تصمیم حقوق" }).click();

  await expect(page.getByRole("alert").filter({
    hasText: "Required permission media.review is missing",
  })).toBeVisible();
  expect(writes.map((item) => item.action)).toEqual(["create", "review"]);
  expect(writes[1].payload.decision).toBe("cleared");
});
