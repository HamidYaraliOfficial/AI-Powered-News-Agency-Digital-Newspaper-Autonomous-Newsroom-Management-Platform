"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  ManagedNewsCategory,
  NewsCategoryPayload,
  NewsCategoryStaffCandidate,
  createNewsCategory,
  deactivateNewsCategory,
  getManagedNewsCategories,
  refreshAccessToken,
  searchNewsCategoryStaff,
  setNewsCategoryActive,
  updateNewsCategory,
} from "@/lib/api";

type CategoryForm = {
  name: string;
  slug: string;
  description: string;
  parent_id: string;
  image_url: string;
  responsible_user_id: string;
  seo_title: string;
  seo_description: string;
  display_order: string;
};

const emptyForm: CategoryForm = {
  name: "",
  slug: "",
  description: "",
  parent_id: "",
  image_url: "",
  responsible_user_id: "",
  seo_title: "",
  seo_description: "",
  display_order: "0",
};

function depthOf(category: ManagedNewsCategory, byId: Map<string, ManagedNewsCategory>): number {
  let depth = 0;
  let parentId = category.parent_id;
  const visited = new Set<string>([category.id]);
  while (parentId && byId.has(parentId) && !visited.has(parentId)) {
    visited.add(parentId);
    depth += 1;
    parentId = byId.get(parentId)?.parent_id ?? null;
  }
  return depth;
}

export function CategoryManager() {
  const [categories, setCategories] = useState<ManagedNewsCategory[]>([]);
  const [form, setForm] = useState<CategoryForm>(emptyForm);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [ownerQuery, setOwnerQuery] = useState("");
  const [ownerResults, setOwnerResults] = useState<NewsCategoryStaffCandidate[]>([]);
  const [selectedOwnerEmail, setSelectedOwnerEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [authorized, setAuthorized] = useState(false);
  const [message, setMessage] = useState("");

  async function loadCategories() {
    await refreshAccessToken();
    const rows = await getManagedNewsCategories();
    setCategories(rows);
    setAuthorized(true);
  }

  useEffect(() => {
    let active = true;
    loadCategories()
      .catch((error: unknown) => {
        if (active) {
          setAuthorized(false);
          setMessage(error instanceof ApiError && error.status === 401
            ? "برای مدیریت دسته‌بندی‌ها وارد حساب کاربری شوید."
            : error instanceof ApiError && error.status === 403
              ? "دسترسی سردبیر ارشد یا مدیر کل لازم است."
              : error instanceof Error ? error.message : "دریافت دسته‌بندی‌ها انجام نشد.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const byId = useMemo(() => new Map(categories.map((category) => [category.id, category])), [categories]);
  const orderedCategories = useMemo(
    () => [...categories].sort((a, b) => a.display_order - b.display_order || a.name.localeCompare(b.name, "fa")),
    [categories],
  );

  function updateField<K extends keyof CategoryForm>(key: K, value: CategoryForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function resetForm() {
    setForm(emptyForm);
    setEditingId(null);
    setOwnerQuery("");
    setOwnerResults([]);
    setSelectedOwnerEmail("");
  }

  function editCategory(category: ManagedNewsCategory) {
    setEditingId(category.id);
    setOwnerQuery("");
    setOwnerResults([]);
    setSelectedOwnerEmail("");
    setForm({
      name: category.name,
      slug: category.slug,
      description: category.description ?? "",
      parent_id: category.parent_id ?? "",
      image_url: category.image_url ?? "",
      responsible_user_id: category.responsible_user_id ?? "",
      seo_title: category.seo_title ?? "",
      seo_description: category.seo_description ?? "",
      display_order: String(category.display_order),
    });
    setMessage("دسته‌بندی برای ویرایش بارگذاری شد.");
  }

  async function searchOwners() {
    if (ownerQuery.trim().length < 2) {
      setMessage("برای جست‌وجوی مسئول سرویس حداقل دو نویسه از ایمیل را وارد کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await searchNewsCategoryStaff(ownerQuery.trim());
      setOwnerResults(result);
      setMessage(result.length ? result.length + " عضو مجاز تحریریه پیدا شد." : "عضو مجاز تحریریه‌ای پیدا نشد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی مسئول سرویس انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  function selectOwner(candidate: NewsCategoryStaffCandidate) {
    updateField("responsible_user_id", candidate.id);
    setSelectedOwnerEmail(candidate.email);
    setOwnerQuery(candidate.email);
    setOwnerResults([]);
    setMessage("مسئول سرویس انتخاب شد.");
  }

  function buildPayload(): NewsCategoryPayload {
    return {
      name: form.name.trim(),
      slug: form.slug.trim(),
      description: form.description.trim() || null,
      parent_id: form.parent_id || null,
      image_url: form.image_url.trim() || null,
      responsible_user_id: form.responsible_user_id.trim() || null,
      seo_title: form.seo_title.trim() || null,
      seo_description: form.seo_description.trim() || null,
      display_order: Number(form.display_order),
    };
  }

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.name.trim() || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(form.slug.trim())) {
      setMessage("نام و URL انگلیسی معتبر برای دسته‌بندی الزامی است.");
      return;
    }
    const displayOrder = Number(form.display_order);
    if (!Number.isInteger(displayOrder) || displayOrder < 0 || displayOrder > 10000) {
      setMessage("ترتیب نمایش باید عددی بین صفر تا ۱۰۰۰۰ باشد.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const payload = buildPayload();
      if (editingId) {
        await updateNewsCategory(editingId, payload);
        setMessage("تغییرات دسته‌بندی ذخیره شد.");
      } else {
        await createNewsCategory(payload);
        setMessage("دسته‌بندی جدید ایجاد شد.");
      }
      resetForm();
      await loadCategories();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ذخیرهٔ دسته‌بندی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function deactivate(category: ManagedNewsCategory) {
    setBusy(true);
    setMessage("");
    try {
      await deactivateNewsCategory(category.id);
      setMessage("دسته‌بندی غیرفعال شد؛ سابقه و ارتباط خبرهای قبلی حفظ شده است.");
      if (editingId === category.id) resetForm();
      await loadCategories();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "غیرفعال‌سازی دسته‌بندی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function reactivate(category: ManagedNewsCategory) {
    setBusy(true);
    setMessage("");
    try {
      await setNewsCategoryActive(category.id, true);
      setMessage("دسته‌بندی دوباره فعال شد و در مسیر عمومی قابل مشاهده است.");
      await loadCategories();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "فعال‌سازی مجدد دسته‌بندی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری دسته‌بندی‌ها...</p></main>;
  }

  if (!authorized) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <section className="newsroom-empty">
          <h1>دسترسی مدیریتی لازم است</h1>
          <p>{message || "برای مدیریت دسته‌بندی‌ها وارد حساب مجاز شوید."}</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Editorial taxonomy</span>
        <h1>مدیریت دسته‌بندی‌های خبری</h1>
        <p>ساختار سلسله‌مراتبی سرویس‌ها، مسئول دسته‌بندی، تصویر و تنظیمات SEO را مدیریت کنید.</p>
        <div className="ai-safety-banner">
          <strong>حفظ پیوستگی محتوا</strong>
          <span>غیرفعال‌سازی دسته‌بندی حذف فیزیکی انجام نمی‌دهد. دسته‌بندی دارای زیرشاخهٔ فعال ابتدا باید سامان‌دهی شود.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div>
            <span className="eyebrow">{editingId ? "Edit category" : "Create category"}</span>
            <h2>{editingId ? "ویرایش دسته‌بندی" : "ایجاد دسته‌بندی جدید"}</h2>
          </div>
          <span className="newsroom-count">{categories.length} دسته‌بندی</span>
        </div>
        <form className="newsroom-form" onSubmit={saveCategory}>
          <div className="newsroom-form-grid">
            <label>نام دسته‌بندی
              <input required minLength={2} maxLength={120} value={form.name} onChange={(event) => updateField("name", event.target.value)} />
            </label>
            <label>URL اختصاصی (Slug)
              <input required dir="ltr" pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={2} maxLength={160} value={form.slug} onChange={(event) => updateField("slug", event.target.value)} placeholder="digital-economy" />
            </label>
            <label>دسته‌بندی والد
              <select value={form.parent_id} onChange={(event) => updateField("parent_id", event.target.value)}>
                <option value="">بدون والد / دسته اصلی</option>
                {orderedCategories.filter((item) => item.id !== editingId && item.is_active).map((item) => (
                  <option key={item.id} value={item.id}>{item.name} ({item.slug})</option>
                ))}
              </select>
            </label>
            <label>ترتیب نمایش
              <input type="number" min={0} max={10000} step={1} required value={form.display_order} onChange={(event) => updateField("display_order", event.target.value)} />
            </label>
            <label className="full-span">توضیحات
              <textarea rows={3} maxLength={500} value={form.description} onChange={(event) => updateField("description", event.target.value)} />
            </label>
            <label>آدرس تصویر دسته‌بندی
              <input type="url" dir="ltr" value={form.image_url} onChange={(event) => updateField("image_url", event.target.value)} placeholder="https://..." />
            </label>
            <label>جست‌وجوی مسئول سرویس با ایمیل
              <div className="category-owner-search">
                <input dir="ltr" type="email" value={ownerQuery} onChange={(event) => setOwnerQuery(event.target.value)} placeholder="editor@example.com" />
                <button type="button" className="session-revoke-button" disabled={busy || ownerQuery.trim().length < 2} onClick={() => void searchOwners()}>جست‌وجو</button>
              </div>
              <small>فقط دبیر سرویس، سردبیر و مدیر کل قابل انتخاب هستند.</small>
              {form.responsible_user_id && (
                <span className="category-owner-selected">
                  مسئول فعلی: {selectedOwnerEmail || form.responsible_user_id}
                  <button type="button" disabled={busy} onClick={() => { updateField("responsible_user_id", ""); setSelectedOwnerEmail(""); setOwnerQuery(""); }}>حذف مسئول</button>
                </span>
              )}
              {ownerResults.length > 0 && (
                <span className="category-owner-results">
                  {ownerResults.map((candidate) => (
                    <button type="button" key={candidate.id} disabled={busy} onClick={() => selectOwner(candidate)}>
                      <strong>{candidate.email}</strong>
                      <small>{candidate.roles.join(" · ")}</small>
                    </button>
                  ))}
                </span>
              )}
            </label>
            <label>عنوان SEO
              <input maxLength={180} value={form.seo_title} onChange={(event) => updateField("seo_title", event.target.value)} />
            </label>
            <label>توضیحات SEO
              <textarea rows={2} maxLength={320} value={form.seo_description} onChange={(event) => updateField("seo_description", event.target.value)} />
            </label>
          </div>
          <div className="newsroom-form-actions">
            <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ذخیره..." : editingId ? "ذخیره تغییرات" : "ایجاد دسته‌بندی"}</button>
            {editingId && <button className="auth-secondary-action" type="button" disabled={busy} onClick={resetForm}>لغو ویرایش</button>}
          </div>
        </form>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Category catalogue</span><h2>فهرست دسته‌بندی‌ها</h2></div>
          <span className="newsroom-count">{categories.filter((item) => item.is_active).length} فعال</span>
        </div>
        {orderedCategories.length === 0 ? (
          <p className="news-empty">هنوز دسته‌بندی ثبت نشده است.</p>
        ) : (
          <div className="account-session-list">
            {orderedCategories.map((category) => (
              <article className="account-session-item" key={category.id} style={{ paddingInlineStart: `${depthOf(category, byId) * 1.25}rem` }}>
                <div className="account-session-copy">
                  <div className="account-session-title">
                    <strong>{category.name}</strong>
                    <span className={category.is_active ? "session-active" : "session-revoked"}>{category.is_active ? "فعال" : "غیرفعال"}</span>
                  </div>
                  <code dir="ltr">/{category.slug}</code>
                  {category.description && <small>{category.description}</small>}
                  <small>ترتیب: {category.display_order} · {category.parent_id ? "زیرشاخه" : "دسته اصلی"}</small>
                  {category.image_url && <small>تصویر: <a href={category.image_url} target="_blank" rel="noopener noreferrer" dir="ltr">مشاهدهٔ تصویر</a></small>}
                  {category.responsible_user_id && <small dir="ltr">مسئول سرویس: {category.responsible_user_id}</small>}
                  {category.seo_title && <small>SEO Title: {category.seo_title}</small>}
                  {category.seo_description && <small>SEO Description: {category.seo_description}</small>}
                </div>
                <div className="account-session-actions">
                  <button type="button" className="session-revoke-button" disabled={busy} onClick={() => editCategory(category)}>ویرایش</button>
                  {category.is_active ? (
                    <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void deactivate(category)}>غیرفعال‌سازی</button>
                  ) : (
                    <button type="button" className="session-revoke-button" disabled={busy} onClick={() => void reactivate(category)}>فعال‌سازی مجدد</button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
