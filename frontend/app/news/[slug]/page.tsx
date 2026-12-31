import type { Metadata } from "next";
import { NewsReader } from "@/components/news-reader";
import { getServerPublishedArticle, getSiteUrl } from "@/lib/public-server";

type PageProps = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const article = await getServerPublishedArticle(slug);
  if (!article) {
    return {
      title: "خبر پیدا نشد",
      robots: { index: false, follow: false },
    };
  }

  const siteUrl = getSiteUrl();
  const canonical = new URL("/news/" + encodeURIComponent(slug), siteUrl);
  return {
    title: article.title,
    description: article.summary.slice(0, 180),
    alternates: { canonical },
    openGraph: {
      type: "article",
      url: canonical,
      title: article.title,
      description: article.summary,
      publishedTime: article.published_at,
      modifiedTime: article.published_at,
      siteName: "دیدبان",
      locale: "fa_IR",
    },
    twitter: {
      card: "summary",
      title: article.title,
      description: article.summary,
    },
  };
}

export default async function NewsArticlePage({ params }: PageProps) {
  const { slug } = await params;
  return <NewsReader slug={slug} siteUrl={getSiteUrl()} />;
}
