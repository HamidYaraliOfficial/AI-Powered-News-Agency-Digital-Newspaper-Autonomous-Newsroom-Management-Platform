import { AuthSecurityDashboardManager } from "@/components/auth-security-dashboard";

export const metadata = {
  title: "Authentication Security | دیدبان",
  description: "پایش تلاش‌های ورود، قفل حساب و رخدادهای سوءاستفاده",
};

export default function AuthSecurityAdminPage() {
  return <AuthSecurityDashboardManager />;
}
