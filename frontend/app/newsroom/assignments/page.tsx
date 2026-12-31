import { AssignmentsBoard } from "@/components/assignments-board";

export const metadata = {
  title: "وظایف تحریریه | دیدبان",
  description: "تخصیص، پیگیری و تاریخچهٔ وظایف اعضای تحریریه",
};

export default async function AssignmentsPage({
  searchParams,
}: {
  searchParams: Promise<{ article_slug?: string }>;
}) {
  const params = await searchParams;
  return <AssignmentsBoard initialArticleSlug={params.article_slug} />;
}
