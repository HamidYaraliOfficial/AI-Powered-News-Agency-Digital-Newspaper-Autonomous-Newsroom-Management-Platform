import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { NewsBrowser } from "@/components/news-browser";
import { getServerNewsTags, getSiteUrl } from "@/lib/public-server";

type TagPageProps = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: TagPageProps): Promise<Metadata> {
  const { slug } = await params;
  const tags = await getServerNewsTags().catch(() => []);
  const tag = tags.find((item) => item.slug === slug);

  if (!tag) {
    return {
      title: "برچسب پیدا نشد | دیدبان",
      robots: { index: false, follow: false },
    };
  }

  const title = "خبرهای مرتبط با " + tag.name;
  const description = "خبرهای منتشرشدهٔ دیدبان دربارهٔ " + tag.name + "؛ فقط نسخه‌های تأییدشده و عمومی.";
  return {
    title,
    description,
    alternates: {
      canonical: new URL("/tag/" + encodeURIComponent(tag.slug), getSiteUrl()),
    },
    openGraph: {
      type: "website",
      title: title + " | دیدبان",
      description,
    },
    twitter: {
      card: "summary",
      title,
      description,
    },
  };
}

export default async function PublicTagPage({ params }: TagPageProps) {
  const { slug } = await params;
  const tags = await getServerNewsTags().catch(() => []);
  const tag = tags.find((item) => item.slug === slug);
  if (!tag) notFound();

  return (
    <main className="tag-page-shell">
      <header className="tag-page-header">
        <div>
          <span className="eyebrow">موضوع خبری · دیدبان</span>
          <h1>#{tag.name}</h1>
          <p>خبرهای مرتبط با این موضوع از میان نسخه‌های منتشرشده و قابل مشاهده برای عموم بازیابی می‌شوند.</p>
          <nav className="tag-page-actions" aria-label="مسیریابی برچسب">
            <a href="/tags">همهٔ برچسب‌ها</a>
            <a href="/search">جست‌وجوی پیشرفته</a>
          </nav>
        </div>
      </header>
      <NewsBrowser mode="search" initialTagSlug={tag.slug} />
    </main>
  );
}
