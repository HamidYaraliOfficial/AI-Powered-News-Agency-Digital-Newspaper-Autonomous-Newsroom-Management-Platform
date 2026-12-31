import { NewsReader } from "@/components/news-reader";

export default async function NewsArticlePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <NewsReader slug={slug} />;
}
