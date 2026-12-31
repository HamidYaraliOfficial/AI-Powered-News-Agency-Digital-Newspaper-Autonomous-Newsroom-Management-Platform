"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  ApiError,
  enableMfa,
  getMfaStatus,
  MfaSetup,
  MfaStatus,
  refreshAccessToken,
  regenerateMfaRecoveryCodes,
  startMfaSetup,
  disableMfa,
} from "@/lib/api";

export function MfaManager() {
  const [status, setStatus] = useState<MfaStatus | null>(null);
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [message, setMessage] = useState("");

  async function loadStatus() {
    await refreshAccessToken();
    setAuthenticated(true);
    setStatus(await getMfaStatus());
  }

  useEffect(() => {
    let active = true;
    loadStatus()
      .catch((error: unknown) => {
        if (active) {
          setAuthenticated(false);
          setMessage(error instanceof ApiError ? error.message : "دریافت وضعیت امنیت حساب ممکن نشد.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function beginSetup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await startMfaSetup(password);
      setSetup(result);
      setCode("");
      setMessage("Secret را در برنامهٔ Authenticator ثبت کنید و کد شش‌رقمی آن را وارد کنید.");
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "شروع راه‌اندازی MFA انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmEnable(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await enableMfa(password, code.trim());
      setRecoveryCodes(result.recovery_codes);
      setSetup(null);
      setCode("");
      setPassword("");
      setStatus(await getMfaStatus());
      setMessage(result.message);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "فعال‌سازی MFA انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function regenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await regenerateMfaRecoveryCodes(password, code.trim());
      setRecoveryCodes(result.recovery_codes);
      setPassword("");
      setCode("");
      setStatus(await getMfaStatus());
      setMessage(result.message);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "صدور مجدد کدهای بازیابی انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function disable(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await disableMfa(password, code.trim());
      setStatus({ enabled: false, remaining_recovery_codes: 0 });
      setRecoveryCodes(null);
      setPassword("");
      setCode("");
      setMessage(result.message);
      setAuthenticated(false);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "غیرفعال‌سازی MFA انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  async function copyRecoveryCodes() {
    if (!recoveryCodes) return;
    try {
      await navigator.clipboard.writeText(recoveryCodes.join("\n"));
      setMessage("کدهای بازیابی در کلیپ‌بورد کپی شدند. آن‌ها را در محل امن نگهداری کنید.");
    } catch {
      setMessage("کپی خودکار ممکن نشد؛ کدها را به‌صورت دستی ذخیره کنید.");
    }
  }

  return (
    <main className="account-security-shell">
      <header className="account-security-header">
        <a className="auth-back" href="/account/security">← بازگشت به امنیت حساب</a>
        <span className="eyebrow">Multi-factor authentication</span>
        <h1>تأیید هویت دومرحله‌ای</h1>
        <p>ورود با گذرواژه به‌تنهایی کافی نخواهد بود. برنامهٔ Authenticator یا یک کد بازیابی نیز لازم است.</p>
      </header>

      {message && <p className="newsroom-message" role="status">{message}</p>}

      {loading ? (
        <p className="news-empty">در حال بررسی وضعیت MFA...</p>
      ) : !authenticated ? (
        <section className="newsroom-empty">
          <h2>ورود لازم است</h2>
          <p>برای تغییر تنظیمات MFA وارد حساب خود شوید.</p>
          <a className="newsroom-primary-link" href="/login">ورود به حساب</a>
        </section>
      ) : (
        <>
          <section className="newsroom-panel">
            <div className="newsroom-panel-heading">
              <div><span className="eyebrow">Authenticator</span><h2>وضعیت MFA</h2></div>
              <span className={status?.enabled ? "session-active" : "session-revoked"}>
                {status?.enabled ? "فعال" : "غیرفعال"}
              </span>
            </div>
            <p className="auth-description">
              {status?.enabled
                ? "MFA فعال است؛ " + status.remaining_recovery_codes + " کد بازیابی استفاده‌نشده باقی مانده است."
                : "برای فعال‌کردن لایهٔ دوم امنیت، یک Authenticator سازگار با TOTP متصل کنید."}
            </p>
          </section>

          {!status?.enabled && !setup && (
            <section className="newsroom-panel">
              <h2>راه‌اندازی Authenticator</h2>
              <p className="tip-privacy-note">برای شروع، گذرواژهٔ فعلی لازم است. Secret فقط هنگام راه‌اندازی نمایش داده می‌شود و در پایگاه داده به‌صورت رمز‌شده نگهداری خواهد شد.</p>
              <form className="mfa-form" onSubmit={beginSetup}>
                <label>گذرواژهٔ فعلی
                  <input type="password" autoComplete="current-password" minLength={1} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} />
                </label>
                <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال ایجاد..." : "ایجاد Secret و شروع راه‌اندازی"}</button>
              </form>
            </section>
          )}

          {setup && (
            <section className="newsroom-panel">
              <span className="eyebrow">Pending enrollment · 10 minutes</span>
              <h2>اتصال برنامهٔ Authenticator</h2>
              <p className="tip-privacy-note">این URI را در دستگاه مورد اعتماد باز کنید یا Secret زیر را به‌صورت دستی در برنامه وارد کنید. فعال‌سازی تا زمانی که یک کد معتبر وارد نشود انجام نمی‌شود.</p>
              <div className="mfa-secret-box">
                <code dir="ltr">{setup.secret}</code>
                <a href={setup.provisioning_uri}>بازکردن در برنامهٔ Authenticator</a>
              </div>
              <form className="mfa-form" onSubmit={confirmEnable}>
                <label>گذرواژهٔ فعلی
                  <input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
                </label>
                <label>کد شش‌رقمی Authenticator
                  <input type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" minLength={6} maxLength={6} required dir="ltr" value={code} onChange={(event) => setCode(event.target.value)} />
                </label>
                <button className="newsroom-primary-button" type="submit" disabled={busy}>{busy ? "در حال تأیید..." : "تأیید کد و فعال‌سازی MFA"}</button>
              </form>
              <p className="tip-privacy-note">Secret تأییدنشده حداکثر ۱۰ دقیقه اعتبار دارد. در صورت انقضا، راه‌اندازی را از ابتدا آغاز کنید.</p>
            </section>
          )}

          {status?.enabled && (
            <>
              <section className="newsroom-panel">
                <h2>کدهای بازیابی</h2>
                <p className="tip-privacy-note">هر کد فقط یک بار قابل استفاده است. در صورت گم‌شدن کدها، با تأیید گذرواژه و کد TOTP می‌توانید مجموعهٔ جدید صادر کنید؛ کدهای قبلی فوراً باطل می‌شوند.</p>
                <form className="mfa-form" onSubmit={regenerate}>
                  <label>گذرواژهٔ فعلی
                    <input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
                  </label>
                  <label>کد Authenticator
                    <input type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" minLength={6} maxLength={6} required dir="ltr" value={code} onChange={(event) => setCode(event.target.value)} />
                  </label>
                  <button className="session-revoke-button" type="submit" disabled={busy}>{busy ? "در حال صدور..." : "صدور مجدد کدهای بازیابی"}</button>
                </form>
              </section>
              <section className="newsroom-panel">
                <h2>خاموش‌کردن MFA</h2>
                <p className="tip-privacy-note">برای جلوگیری از غیرفعال‌سازی ناخواسته، گذرواژه و کد TOTP لازم است. همهٔ نشست‌های فعلی پس از این عملیات باطل می‌شوند.</p>
                <form className="mfa-form" onSubmit={disable}>
                  <label>گذرواژهٔ فعلی
                    <input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
                  </label>
                  <label>کد Authenticator
                    <input type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" minLength={6} maxLength={6} required dir="ltr" value={code} onChange={(event) => setCode(event.target.value)} />
                  </label>
                  <button className="session-revoke-all" type="submit" disabled={busy}>{busy ? "در حال انجام..." : "غیرفعال‌سازی MFA و بستن نشست‌ها"}</button>
                </form>
              </section>
            </>
          )}

          {recoveryCodes && (
            <section className="newsroom-private-tip">
              <h2>کدهای بازیابی — فقط همین بار نمایش داده می‌شوند</h2>
              <p className="tip-privacy-note">این کدها دوباره از سرور قابل بازیابی نیستند. آن‌ها را در password manager یا محل امن دیگری ذخیره کنید.</p>
              <div className="mfa-recovery-grid">
                {recoveryCodes.map((item) => <code key={item} dir="ltr">{item}</code>)}
              </div>
              <button className="newsroom-primary-button" type="button" onClick={copyRecoveryCodes}>کپی همهٔ کدها</button>
              <button className="auth-secondary-action" type="button" onClick={() => setRecoveryCodes(null)}>کدها را ذخیره کردم و بستن</button>
            </section>
          )}
        </>
      )}
    </main>
  );
}
