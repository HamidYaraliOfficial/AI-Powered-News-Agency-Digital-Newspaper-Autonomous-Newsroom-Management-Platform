import { NewsBrowser } from "@/components/news-browser";

export const metadata = {
  title: "آرشیو روزنامه | دیدبان",
  description: "آرشیو ماهانهٔ خبرهای منتشرشده",
};

export default function ArchivePage() {
  return <NewsBrowser mode="archive" />;
}
