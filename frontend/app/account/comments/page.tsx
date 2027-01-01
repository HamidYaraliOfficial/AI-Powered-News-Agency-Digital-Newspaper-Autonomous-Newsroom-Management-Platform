import { MyNewsComments } from "@/components/my-news-comments";

export const metadata = {
  title: "دیدگاه‌های من | دیدبان",
  description: "مشاهدهٔ وضعیت، ویرایش و اعتراض به دیدگاه‌های ثبت‌شده",
  robots: { index: false, follow: false },
};

export default function MyCommentsPage() {
  return <MyNewsComments />;
}
