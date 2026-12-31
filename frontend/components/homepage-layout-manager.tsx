"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  BreakingPriority,
  HomepageLayout,
  HomepageSection,
  HomepageSectionInput,
  HomepageSectionTheme,
  HomepageSectionType,
  HomepageStory,
  HomepageTheme,
  NewsCategoryItem,
  getHomepageLayout,
  getPublicNewsCategories,
  refreshAccessToken,
  saveHomepageLayout,
  searchPublishedNews,
} from "@/lib/api";

type SectionDraft = Omit<HomepageSection, "created_at" | "updated_at" | "selected_stories" | "starts_at" | "ends_at"> & {
  starts_at: string;
  ends_at: string;
  selected_stories: HomepageStory[];
};

const sectionTypes: { value: HomepageSectionType; label: string }[] = [
  { value: "lead", label: "خبر اصلی" },
  { value: "breaking", label: "خبر فوری" },
  { value: "featured", label: "اخبار منتخب" },
  { value: "latest", label: "جدیدترین اخبار" },
  { value: "category", label: "بخش دسته‌بندی" },
  { value: "custom", label: "بخش سفارشی" },
];

function localInputDate(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function toDraft(section: HomepageSection): SectionDraft {
  return {
    ...section,
    starts_at: localInputDate(section.starts_at),
    ends_at: localInputDate(section.ends_at),
  };
}

function toInput(section: SectionDraft, index: number): HomepageSectionInput {
  return {
    id: section.id,
    section_key: section.section_key.trim(),
    title: section.title.trim(),
    section_type: section.section_type,
    category_id: section.section_type === "category" ? section.category_id : null,
    selected_article_ids: section.selected_article_ids,
    display_order: (index + 1) * 10,
    story_limit: Number(section.story_limit),
    is_visible: section.is_visible,
    starts_at: section.starts_at ? new Date(section.starts_at).toISOString() : null,
    ends_at: section.ends_at ? new Date(section.ends_at).toISOString() : null,
    theme: section.theme,
    breaking_priority: section.breaking_priority,
  };
}

function newSection(index: number): SectionDraft {
  const sectionKey = "custom-section-" + (Date.now().toString(36) + index);
  return {
    id: undefined as unknown as string,
    section_key: sectionKey,
    title: "بخش جدید",
    section_type: "latest",
    category_id: null,
    selected_article_ids: [],
    display_order: (index + 1) * 10,
    story_limit: 4,
    is_visible: true,
    starts_at: "",
    ends_at: "",
    theme: "editorial",
    breaking_priority: "normal",
    selected_stories: [],
  };
}

export function HomepageLayoutManager() {
  const [theme, setTheme] = useState<HomepageTheme>("editorial");
  const [sections, setSections] = useState<SectionDraft[]>([]);
  const [categories, setCategories] = useState<NewsCategoryItem[]>([]);
  const [searchQueries, setSearchQueries] = useState<Record<string, string>>({});
  const [searchResults, setSearchResults] = useState<Record<string, HomepageStory[]>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [authorized, setAuthorized] = useState(false);
  const [message, setMessage] = useState("");

  async function load() {
    await refreshAccessToken();
    const [layout, categoryRows] = await Promise.all([getHomepageLayout(), getPublicNewsCategories()]);
    setTheme(layout.theme);
    setSections(layout.sections.map(toDraft));
    setCategories(categoryRows);
    setAuthorized(true);
  }

  useEffect(() => {
    let active = true;
    load()
      .catch((error: unknown) => {
        if (active) {
          setAuthorized(false);
          setMessage(error instanceof ApiError && error.status === 403
            ? "دسترسی سردبیر ارشد یا مدیر کل لازم است."
            : error instanceof Error ? error.message : "دریافت چیدمان صفحهٔ اصلی انجام نشد.");
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const activeCategories = useMemo(() => categories.filter((category) => category.id), [categories]);

  function updateSection<K extends keyof SectionDraft>(key: string, field: K, value: SectionDraft[K]) {
    setSections((current) => current.map((section) => section.section_key === key ? { ...section, [field]: value } : section));
  }

  async function searchStories(section: SectionDraft) {
    const query = searchQueries[section.section_key]?.trim() ?? "";
    if (query.length < 2) {
      setMessage("برای جست‌وجوی خبر حداقل دو نویسه وارد کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await searchPublishedNews({ q: query, page: 1, page_size: 10 });
      setSearchResults((current) => ({ ...current, [section.section_key]: result.items }));
      setMessage(result.items.length ? result.items.length + " خبر منتشرشده پیدا شد." : "خبر منتشرشده‌ای پیدا نشد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی خبر انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  function addStory(section: SectionDraft, story: HomepageStory) {
    if (section.selected_article_ids.includes(story.id)) return;
    if (section.selected_article_ids.length >= section.story_limit) {
      setMessage("تعداد خبرهای انتخاب‌شده از سقف این بخش بیشتر است.");
      return;
    }
    setSections((current) => current.map((item) => item.section_key === section.section_key
      ? { ...item, selected_article_ids: [...item.selected_article_ids, story.id], selected_stories: [...item.selected_stories, story] }
      : item));
    setSearchResults((current) => ({ ...current, [section.section_key]: [] }));
    setMessage("خبر به بخش اضافه شد.");
  }

  function removeStory(section: SectionDraft, storyId: string) {
    setSections((current) => current.map((item) => item.section_key === section.section_key
      ? {
          ...item,
          selected_article_ids: item.selected_article_ids.filter((id) => id !== storyId),
          selected_stories: item.selected_stories.filter((story) => story.id !== storyId),
        }
      : item));
  }

  function moveSection(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= sections.length) return;
    setSections((current) => {
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  async function save() {
    if (sections.some((section) => !section.title.trim() || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(section.section_key.trim()))) {
      setMessage("عنوان و کلید انگلیسی معتبر برای تمام بخش‌ها الزامی است.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const payload = {
        theme,
        sections: sections.map((section, index) => toInput(section, index)),
      };
      const result: HomepageLayout = await saveHomepageLayout(payload);
      setSections(result.sections.map(toDraft));
      setTheme(result.theme);
      setMessage("چیدمان صفحهٔ اصلی ذخیره شد و رویداد آن در audit ثبت شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ذخیرهٔ چیدمان انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری چیدمان صفحهٔ اصلی...</p></main>;
  if (!authorized) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <section className="newsroom-empty">
          <h1>دسترسی مدیریتی لازم است</h1>
          <p>{message || "برای مدیریت صفحهٔ اصلی وارد حساب مجاز شوید."}</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <a className="auth-back" href="/newsroom">← بازگشت به میز تحریریه</a>
        <span className="eyebrow">Editorial homepage composer</span>
        <h1>مدیریت صفحهٔ اصلی روزنامه</h1>
        <p>ترتیب، نمایش، زمان‌بندی، تعداد خبر و پوستهٔ هر بخش را بدون تغییر کد مدیریت کنید.</p>
        <div className="ai-safety-banner">
          <strong>انتشار امن</strong>
          <span>چیدمان صفحهٔ اصلی فقط نسخه‌های منتشرشده را نمایش می‌دهد. پیش‌نویس و خبر در انتظار تأیید وارد خروجی عمومی نمی‌شود.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Global appearance</span><h2>پوستهٔ کلی روزنامه</h2></div>
        </div>
        <label className="homepage-theme-control">پوستهٔ صفحهٔ اصلی
          <select value={theme} onChange={(event) => setTheme(event.target.value as HomepageTheme)}>
            <option value="editorial">روزنامه‌ای</option>
            <option value="classic">کلاسیک</option>
            <option value="minimal">مینیمال</option>
            <option value="magazine">مجله‌ای</option>
          </select>
        </label>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Page sections</span><h2>بخش‌های صفحهٔ اصلی</h2></div>
          <span className="newsroom-count">{sections.length} بخش</span>
        </div>
        <div className="homepage-section-list">
          {sections.map((section, index) => (
            <article className="homepage-section-card" key={section.id ?? section.section_key}>
              <header className="homepage-section-card-header">
                <div><span className="eyebrow">بخش {index + 1}</span><strong>{section.title}</strong><code dir="ltr">{section.section_key}</code></div>
                <div className="homepage-order-controls">
                  <button type="button" disabled={busy || index === 0} onClick={() => moveSection(index, -1)} aria-label="انتقال به بالا">↑</button>
                  <button type="button" disabled={busy || index === sections.length - 1} onClick={() => moveSection(index, 1)} aria-label="انتقال به پایین">↓</button>
                  <button type="button" disabled={busy} onClick={() => setSections((current) => current.filter((item) => item.section_key !== section.section_key))}>حذف از چیدمان</button>
                </div>
              </header>

              <div className="newsroom-form-grid">
                <label>عنوان بخش
                  <input value={section.title} onChange={(event) => updateSection(section.section_key, "title", event.target.value)} />
                </label>
                <label>کلید URL / شناسه
                  <input dir="ltr" value={section.section_key} onChange={(event) => updateSection(section.section_key, "section_key", event.target.value)} />
                </label>
                <label>نوع بخش
                  <select value={section.section_type} onChange={(event) => updateSection(section.section_key, "section_type", event.target.value as HomepageSectionType)}>
                    {sectionTypes.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                  </select>
                </label>
                {section.section_type === "category" && (
                  <label>دسته‌بندی
                    <select value={section.category_id ?? ""} onChange={(event) => updateSection(section.section_key, "category_id", event.target.value || null)}>
                      <option value="">انتخاب دسته‌بندی</option>
                      {activeCategories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
                    </select>
                  </label>
                )}
                <label>تعداد خبر
                  <input type="number" min={1} max={30} value={section.story_limit} onChange={(event) => updateSection(section.section_key, "story_limit", Number(event.target.value))} />
                </label>
                <label>پوستهٔ بخش
                  <select value={section.theme} onChange={(event) => updateSection(section.section_key, "theme", event.target.value as HomepageSectionTheme)}>
                    <option value="editorial">روزنامه‌ای</option><option value="compact">فشرده</option><option value="image-led">تصویرمحور</option>
                  </select>
                </label>
                {section.section_type === "breaking" && (
                  <label>اولویت خبر فوری
                    <select value={section.breaking_priority} onChange={(event) => updateSection(section.section_key, "breaking_priority", event.target.value as BreakingPriority)}>
                      <option value="normal">عادی</option><option value="important">مهم</option><option value="urgent">فوری</option><option value="critical">بحرانی</option>
                    </select>
                  </label>
                )}
                <label>شروع نمایش
                  <input type="datetime-local" value={section.starts_at} onChange={(event) => updateSection(section.section_key, "starts_at", event.target.value)} />
                </label>
                <label>پایان نمایش
                  <input type="datetime-local" value={section.ends_at} onChange={(event) => updateSection(section.section_key, "ends_at", event.target.value)} />
                </label>
                <label className="homepage-visible-toggle">
                  <input type="checkbox" checked={section.is_visible} onChange={(event) => updateSection(section.section_key, "is_visible", event.target.checked)} />
                  نمایش در صفحهٔ عمومی
                </label>
              </div>

              <div className="homepage-story-picker">
                <strong>انتخاب خبرهای این بخش</strong>
                <div className="homepage-story-search">
                  <input
                    value={searchQueries[section.section_key] ?? ""}
                    onChange={(event) => setSearchQueries((current) => ({ ...current, [section.section_key]: event.target.value }))}
                    placeholder="جست‌وجو در اخبار منتشرشده"
                  />
                  <button type="button" className="newsroom-primary-button" disabled={busy} onClick={() => void searchStories(section)}>جست‌وجو</button>
                </div>
                {section.selected_stories.length > 0 ? (
                  <div className="homepage-selected-stories">
                    {section.selected_stories.map((story) => (
                      <div key={story.id}>
                        <span>{story.title}</span>
                        <button type="button" disabled={busy} onClick={() => removeStory(section, story.id)}>حذف</button>
                      </div>
                    ))}
                  </div>
                ) : section.selected_article_ids.length > 0 ? (
                  <p className="news-empty">شناسهٔ خبرهای انتخاب‌شده: {section.selected_article_ids.join("، ")}</p>
                ) : (
                  <p className="news-empty">خبر مشخصی انتخاب نشده است؛ بخش از آخرین خبرهای مجاز تغذیه می‌شود.</p>
                )}
                {(searchResults[section.section_key] ?? []).length > 0 && (
                  <div className="homepage-search-results">
                    {(searchResults[section.section_key] ?? []).map((story) => (
                      <button key={story.id} type="button" disabled={busy || section.selected_article_ids.length >= section.story_limit} onClick={() => addStory(section, story)}>
                        <strong>{story.title}</strong><small>{story.slug}</small>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
        <div className="homepage-layout-actions">
          <button type="button" className="auth-secondary-action" disabled={busy} onClick={() => setSections((current) => [...current, newSection(current.length)])}>افزودن بخش جدید</button>
          <button type="button" className="newsroom-primary-button" disabled={busy} onClick={() => void save()}>{busy ? "در حال ذخیره..." : "ذخیرهٔ چیدمان"}</button>
        </div>
      </section>
    </main>
  );
}
