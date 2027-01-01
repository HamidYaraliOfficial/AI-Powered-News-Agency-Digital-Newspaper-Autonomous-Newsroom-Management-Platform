import { CommentModerationManager } from "@/components/comment-moderation-manager";

export const metadata = {
  title: "میز نظارت بر دیدگاه‌ها | دیدبان",
  description: "مدیریت انسانی دیدگاه‌ها، گزارش‌های تخلف و اعتراض‌های کاربران",
  robots: { index: false, follow: false },
};

export default function CommentModerationPage() {
  return <CommentModerationManager />;
}
