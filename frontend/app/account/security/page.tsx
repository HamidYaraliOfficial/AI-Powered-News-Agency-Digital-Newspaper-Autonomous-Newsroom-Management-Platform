import { SessionManager } from "@/components/session-manager";

export const metadata = {
  title: "امنیت حساب | دیدبان",
  description: "مشاهده و ابطال نشست‌های فعال حساب",
};

export default function AccountSecurityPage() {
  return <SessionManager />;
}
