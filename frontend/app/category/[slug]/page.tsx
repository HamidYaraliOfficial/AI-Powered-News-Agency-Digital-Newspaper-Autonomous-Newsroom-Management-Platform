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
  const title = category.seo_title || category.name;
  const description =
    category.seo_description ||
    category.description ||
    "خبرهای منتشرشده در دستهٔ " + category.name;
  return {
    title,
    description,
    alternates: {
      canonical: new URL("/category/" + encodeURIComponent(slug), getSiteUrl()),
    },
    openGraph: {
      type: "website",
      title: title + " | دیدبان",
      description,
      ...(category.image_url ? { images: [{ url: category.image_url, alt: category.name }] } : {}),
    },
    twitter: {
      card: category.image_url ? "summary_large_image" : "summary",
      title,
      description,
      ...(category.image_url ? { images: [category.image_url] } : {}),
    },
  };
}

export default async function CategoryPage({ params }: CategoryPageProps) {
  const { slug } = await params;
  const categories = await getServerNewsCategories();
  const category = categories.find((item) => item.slug === slug);
  if (!category) notFound();
  const children = categories.filter((item) => item.parent_id === category.id);

  return (
    <main className="category-page-shell">
      <header className="category-page-header">
        <div className="category-page-heading">
          <span className="eyebrow">سرویس خبری · دیدبان</span>
          <h1>{category.name}</h1>
          {category.description && <p>{category.description}</p>}
          {children.length > 0 && (
            <nav className="category-child-navigation" aria-label={"زیرشاخه‌های " + category.name}>
              {children.map((child) => (
                <a key={child.id} href={"/category/" + encodeURIComponent(child.slug)}>
                  {child.name}
                </a>
              ))}
            </nav>
          )}
        </div>
        {category.image_url && (
          <div className="category-page-image">
            <img src={category.image_url} alt={"تصویر سرویس " + category.name} loading="eager" />
          </div>
        )}
      </header>
      <NewsBrowser mode="search" initialCategorySlug={slug} />
    </main>
  );
}
