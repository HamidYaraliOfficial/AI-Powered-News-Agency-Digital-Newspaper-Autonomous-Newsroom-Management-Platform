import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { NewsBrowser } from "@/components/news-browser";
import { getServerNewsCategories, getSiteUrl } from "@/lib/public-server";

type CategoryPageProps = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: CategoryPageProps): Promise<Metadata> {
  const { slug } = await params;
  const categories = await getServerNewsCategories();
  const category = categories.find((item) => item.slug === slug);
  if (!category) {
    return {
      title: "دسته‌بندی پیدا نشد",
      robots: { index: false, follow: false },
    };
  }
  return {
    title: category.name,
    description: category.description || "خبرهای منتشرشده در دستهٔ " + category.name,
    alternates: {
      canonical: new URL("/category/" + encodeURIComponent(slug), getSiteUrl()),
    },
    openGraph: {
      type: "website",
      title: category.name + " | دیدبان",
      description: category.description || "خبرهای منتشرشده در این دسته‌بندی",
    },
  };
}

export default async function CategoryPage({ params }: CategoryPageProps) {
  const { slug } = await params;
  const categories = await getServerNewsCategories();
  if (!categories.some((item) => item.slug === slug)) notFound();
  return <NewsBrowser mode="search" initialCategorySlug={slug} />;
}
