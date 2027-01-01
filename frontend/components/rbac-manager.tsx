"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  ApiUser,
  getRBACRoleCatalog,
  getUserRBACAssignments,
  RBACRoleAssignmentDto,
  RBACRoleDto,
  RBACUserSearchResult,
  refreshAccessToken,
  searchRBACUsers,
  updateUserRBACRoles,
} from "@/lib/api";

function fmtDate(value: string | null): string {
  return value ? new Date(value).toLocaleString("fa-IR") : "بدون تاریخ انقضا";
}

export function RBACManager() {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [authorized, setAuthorized] = useState(false);
  const [roles, setRoles] = useState<RBACRoleDto[]>([]);
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<RBACUserSearchResult[]>([]);
  const [selected, setSelected] = useState<RBACUserSearchResult | null>(null);
  const [assignments, setAssignments] = useState<RBACRoleAssignmentDto[]>([]);
  const [selectedRoles, setSelectedRoles] = useState<string[]>([]);
  const [primaryRole, setPrimaryRole] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([refreshAccessToken(), getRBACRoleCatalog()])
      .then(([currentUser, catalog]) => {
        if (!active) return;
        setUser(currentUser);
        setRoles(catalog);
        setAuthorized(true);
      })
      .catch((error: unknown) => {
        if (active) setMessage(error instanceof ApiError ? error.message : "دریافت اطلاعات RBAC انجام نشد.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const availableRoles = useMemo(
    () => roles.filter((role) => role.is_system),
    [roles],
  );

  async function searchUsers(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (query.trim().length < 3) {
      setMessage("برای جست‌وجو حداقل سه نویسه از ایمیل وارد کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await searchRBACUsers(query.trim());
      setUsers(result);
      setSelected(null);
      setAssignments([]);
      setSelectedRoles([]);
      setPrimaryRole("");
      setMessage(result.length ? result.length + " حساب پیدا شد." : "حسابی با این عبارت پیدا نشد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "جست‌وجوی حساب انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function chooseUser(target: RBACUserSearchResult) {
    setBusy(true);
    setMessage("");
    try {
      const rows = await getUserRBACAssignments(target.id);
      const active = rows.filter((row) => row.is_active);
      setSelected(target);
      setAssignments(rows);
      const activeRoles = active.map((row) => row.role_slug);
      setSelectedRoles(activeRoles.length ? activeRoles : [target.primary_role]);
      setPrimaryRole(activeRoles.includes(target.primary_role) ? target.primary_role : (activeRoles[0] ?? target.primary_role));
      setExpiresAt("");
      setMessage("انتساب‌های نقش این حساب بارگذاری شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "دریافت نقش‌های حساب انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  function toggleRole(slug: string, checked: boolean) {
    const next = checked
      ? [...new Set([...selectedRoles, slug])]
      : selectedRoles.filter((item) => item !== slug);
    setSelectedRoles(next);
    if (!next.includes(primaryRole)) setPrimaryRole(next[0] ?? "");
  }

  async function saveRoles(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    if (!selectedRoles.length || !primaryRole || !selectedRoles.includes(primaryRole)) {
      setMessage("حداقل یک نقش انتخاب کنید و نقش اصلی را از بین همان نقش‌ها تعیین کنید.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const expiry = expiresAt ? new Date(expiresAt).toISOString() : null;
      await updateUserRBACRoles(selected.id, {
        roles: selectedRoles,
        primary_role: primaryRole,
        expires_at: expiry,
      });
      const rows = await getUserRBACAssignments(selected.id);
      setAssignments(rows);
      setMessage("انتساب نقش‌ها ثبت و رویداد آن در audit ذخیره شد.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "ذخیرهٔ نقش‌ها انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main className="ai-control-shell"><p className="news-empty">در حال بارگذاری کاتالوگ RBAC...</p></main>;
  }

  if (!user || !authorized) {
    return (
      <main className="ai-control-shell">
        <a className="auth-back" href="/">← بازگشت</a>
        <section className="newsroom-empty">
          <h1>دسترسی مدیرکل لازم است</h1>
          <p>مدیریت نقش‌ها و مجوزها فقط برای super_admin مجاز است.</p>
          <a className="newsroom-primary-link" href="/login">ورود</a>
        </section>
      </main>
    );
  }

  return (
    <main className="ai-control-shell">
      <header className="ai-control-header">
        <div className="admin-quick-links">
          <a className="auth-back" href="/admin/ai">← بازگشت به AI Control Center</a>
          <a className="newsroom-primary-link" href="/admin/security">پایش امنیت حساب‌ها</a>
        </div>
        <span className="eyebrow">Role-Based Access Control</span>
        <h1>مدیریت نقش‌ها و مجوزها</h1>
        <p>انتساب چندنقشی، تعیین نقش اصلی و تاریخ انقضا. تغییرات نقش در audit ثبت می‌شوند.</p>
        <div className="ai-safety-banner">
          <strong>اصل حداقل دسترسی</strong>
          <span>نقش‌های تکمیلی فقط در صورت نیاز تخصیص داده شوند. آخرین super_admin قابل حذف نیست و مدیر ارشد نمی‌تواند نقش اصلی مدیریتی خودش را از دست بدهد.</span>
        </div>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Role catalog</span><h2>کاتالوگ نقش‌ها و مجوزها</h2></div>
          <span className="newsroom-count">{roles.length} نقش</span>
        </div>
        <div className="rbac-role-catalog">
          {roles.map((role) => (
            <article key={role.id} className="rbac-role-card">
              <strong>{role.display_name}</strong>
              <code dir="ltr">{role.slug}</code>
              <p>{role.description}</p>
              <small>{role.permissions.length} مجوز</small>
              <div className="rbac-permissions">
                {role.permissions.map((permission) => <code key={permission} dir="ltr">{permission}</code>)}
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="newsroom-panel">
        <div className="newsroom-panel-heading">
          <div><span className="eyebrow">Account lookup</span><h2>جست‌وجوی حساب</h2></div>
        </div>
        <form className="ai-form-grid" onSubmit={searchUsers}>
          <label>بخشی از ایمیل کاربر
            <input type="text" minLength={3} maxLength={254} dir="ltr" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="name@example.com" />
          </label>
          <button className="newsroom-primary-button" type="submit" disabled={busy || query.trim().length < 3}>جست‌وجو</button>
        </form>
        {users.length > 0 && (
          <div className="rbac-user-list">
            {users.map((target) => (
              <button
                type="button"
                key={target.id}
                className={"rbac-user-row" + (selected?.id === target.id ? " selected" : "")}
                disabled={busy}
                onClick={() => void chooseUser(target)}
              >
                <span><strong>{target.email}</strong><small>{target.id}</small></span>
                <span>{target.primary_role} · {target.is_active ? "فعال" : "غیرفعال"}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <>
          <section className="newsroom-panel">
            <div className="newsroom-panel-heading">
              <div><span className="eyebrow">Assignment editor</span><h2>{selected.email}</h2></div>
              <span className={selected.is_active ? "session-active" : "session-revoked"}>{selected.is_active ? "حساب فعال" : "حساب غیرفعال"}</span>
            </div>
            <form className="rbac-assignment-form" onSubmit={saveRoles}>
              <fieldset disabled={busy} className="rbac-role-checkboxes">
                <legend>نقش‌های فعال موردنیاز</legend>
                {availableRoles.map((role) => (
                  <label key={role.id}>
                    <input
                      type="checkbox"
                      checked={selectedRoles.includes(role.slug)}
                      onChange={(event) => toggleRole(role.slug, event.target.checked)}
                    />
                    <span><strong>{role.display_name}</strong><small dir="ltr">{role.slug}</small></span>
                  </label>
                ))}
              </fieldset>
              <label>نقش اصلی
                <select required disabled={busy || !selectedRoles.length} value={primaryRole} onChange={(event) => setPrimaryRole(event.target.value)}>
                  {selectedRoles.map((slug) => {
                    const role = roles.find((item) => item.slug === slug);
                    return <option key={slug} value={slug}>{role?.display_name ?? slug}</option>;
                  })}
                </select>
              </label>
              <label>انقضای اختیاری انتساب‌ها
                <input type="datetime-local" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} />
              </label>
              <p className="tip-privacy-note">در صورت خالی‌بودن زمان، نقش‌ها بدون انقضای زمانی می‌مانند. ذخیره، نقش‌های خارج‌شده از فهرست را لغو و نقش‌های انتخاب‌شده را فعال/ایجاد می‌کند.</p>
              <button className="newsroom-primary-button" type="submit" disabled={busy || !selectedRoles.length || !primaryRole}>ذخیرهٔ انتساب نقش‌ها</button>
            </form>
          </section>

          <section className="newsroom-panel">
            <div className="newsroom-panel-heading">
              <div><span className="eyebrow">Assignment history</span><h2>سابقهٔ انتساب‌ها</h2></div>
              <span className="newsroom-count">{assignments.length} مورد</span>
            </div>
            {assignments.length === 0 ? <p className="news-empty">سابقه‌ای ثبت نشده است.</p> : (
              <div className="rbac-assignment-history">
                {assignments.map((item) => (
                  <article key={item.id}>
                    <strong>{item.display_name} <code dir="ltr">{item.role_slug}</code></strong>
                    <span className={item.is_active ? "session-active" : "session-revoked"}>{item.is_active ? "فعال" : "لغوشده/منقضی"}</span>
                    <small>اعطا: {new Date(item.created_at).toLocaleString("fa-IR")}</small>
                    <small>انقضا: {fmtDate(item.expires_at)}</small>
                    {item.revoked_at && <small>لغو: {new Date(item.revoked_at).toLocaleString("fa-IR")}</small>}
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
