import { NewsBrowser } from "@/components/news-browser";

export const metadata = {
  title: "جست‌وجوی خبرها | دیدبان",
  description: "جست‌وجو و مرور خبرهای منتشرشده در روزنامهٔ دیدبان",
};

export default function SearchPage() {
  return <NewsBrowser mode="search" />;
}
