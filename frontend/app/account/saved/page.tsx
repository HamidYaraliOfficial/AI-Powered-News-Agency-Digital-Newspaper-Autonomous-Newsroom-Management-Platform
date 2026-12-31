import { SavedNewsLibrary } from "@/components/saved-news-library";

export const metadata = {
  title: "خبرهای ذخیره‌شده | دیدبان",
  description: "فهرست خصوصی خبرهای نشانک‌گذاری‌شده",
  robots: { index: false, follow: false },
};

export default function SavedNewsPage() {
  return <SavedNewsLibrary />;
}
