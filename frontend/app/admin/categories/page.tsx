import { CategoryManager } from "@/components/category-manager";

export const metadata = {
  title: "News Category Management | دیدبان",
  description: "مدیریت سلسله‌مراتبی دسته‌بندی‌های خبری و تنظیمات SEO",
};

export default function NewsCategoriesAdminPage() {
  return <CategoryManager />;
}
