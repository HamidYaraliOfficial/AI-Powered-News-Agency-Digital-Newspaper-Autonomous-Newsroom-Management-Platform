import { ReaderFeedbackManager } from "@/components/reader-feedback-manager";

export const metadata = {
  title: "صندوق اصلاحیه و شکایت | دیدبان",
  description: "مدیریت محرمانه پرونده‌های اصلاحیه و شکایت خوانندگان",
  robots: { index: false, follow: false },
};

export default function ReaderFeedbackAdminPage() {
  return <ReaderFeedbackManager />;
}
