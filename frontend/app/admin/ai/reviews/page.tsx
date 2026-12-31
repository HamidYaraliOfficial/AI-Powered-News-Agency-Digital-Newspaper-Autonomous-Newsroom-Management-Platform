import { AIAgentReviewInbox } from "@/components/ai-review-inbox";

export const metadata = {
  title: "صندوق بازبینی AI | دیدبان",
  description: "بازبینی مستقل و ثبت تصمیم ممیزی برای خروجی‌های عامل‌های هوشمند",
  robots: { index: false, follow: false },
};

export default function AIAgentReviewPage() {
  return <AIAgentReviewInbox />;
}
