import { NotificationsInbox } from "@/components/notifications-inbox";
import { NotificationPreferencesPanel } from "@/components/notification-preferences";

export const metadata = {
  title: "اعلان‌های من | دیدبان",
  description: "اعلان‌های خصوصی حساب و تحریریه",
};

export default function NotificationsPage() {
  return <><NotificationPreferencesPanel /><NotificationsInbox /></>;
}
