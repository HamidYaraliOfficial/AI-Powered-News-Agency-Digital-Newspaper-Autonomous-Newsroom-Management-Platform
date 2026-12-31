import { StaffMessagingWorkspace } from "@/components/staff-messaging-workspace";

export const metadata = {
  title: "پیام‌رسان داخلی تحریریه | دیدبان",
  description: "گفت‌وگوهای خصوصی و مرتبط با پرونده‌های خبری",
  robots: { index: false, follow: false },
};

export default function NewsroomMessagesPage() {
  return <StaffMessagingWorkspace />;
}
