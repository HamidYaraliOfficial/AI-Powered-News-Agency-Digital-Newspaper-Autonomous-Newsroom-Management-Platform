import { MediaRightsManager } from "@/components/media-rights-manager";

export const metadata = {
  title: "کتابخانهٔ رسانه و حقوق انتشار | دیدبان",
  description: "ثبت مجوز، منبع، کاربرد مجاز و بررسی حقوق نشر دارایی‌های رسانه‌ای",
  robots: { index: false, follow: false },
};

export default function MediaRightsPage() {
  return <MediaRightsManager />;
}
