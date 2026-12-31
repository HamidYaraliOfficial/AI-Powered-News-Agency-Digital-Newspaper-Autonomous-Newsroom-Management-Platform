import { ReaderFeedbackPortal } from "@/components/reader-feedback-portal";

export const metadata = {
  title: "ارتباط با تحریریه | دیدبان",
  description: "ثبت و پیگیری امن درخواست اصلاح خبر یا شکایت خوانندگان",
  robots: { index: false, follow: false },
};

export default function ReaderFeedbackPage() {
  return <ReaderFeedbackPortal />;
}
