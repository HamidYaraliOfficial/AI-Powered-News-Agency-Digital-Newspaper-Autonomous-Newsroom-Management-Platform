import { SessionManager } from "@/components/session-manager";

export const metadata = {
  title: "امنیت حساب | دیدبان",
  description: "مشاهده و ابطال نشست‌های فعال حساب",
};

export default function AccountSecurityPage() {
  return <><SessionManager /><div className="account-security-shell"><a className="account-security-link" href="/account/mfa">تنظیم تأیید هویت دومرحله‌ای (MFA)</a></div></>;
}
