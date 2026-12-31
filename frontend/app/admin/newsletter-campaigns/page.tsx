import { NewsletterCampaignsManager } from "@/components/newsletter-campaigns-manager";

export const metadata = {
  title: "مدیریت کمپین‌های خبرنامه | دیدبان",
  description: "ایجاد و زمان‌بندی خبرنامه‌های منتخب و خلاصهٔ روزانه",
  robots: { index: false, follow: false },
};

export default function NewsletterCampaignsPage() {
  return <NewsletterCampaignsManager />;
}
