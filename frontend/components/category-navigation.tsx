"use client";

import { useEffect, useState } from "react";
import { getPublicNewsCategories, NewsCategoryItem } from "@/lib/api";

export function CategoryNavigation() {
  const [categories, setCategories] = useState<NewsCategoryItem[]>([]);

  useEffect(() => {
    let active = true;
    getPublicNewsCategories()
      .then((items) => {
        if (active) setCategories(items);
      })
      .catch(() => {
        if (active) setCategories([]);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <nav className="section-nav" aria-label="دسته‌بندی‌ها">
      {categories.map((category) => (
        <a href={"/category/" + encodeURIComponent(category.slug)} key={category.id}>
          {category.name}
        </a>
      ))}
      <a className="account-link" href="/search">جست‌وجو</a>
      <a className="account-link" href="/tags">برچسب‌ها</a>
      <a className="account-link" href="/archive">آرشیو</a>
      <a className="account-link" href="/rss.xml">RSS</a>
      <a className="account-link" href="/newsletter">خبرنامه</a>
      <a className="account-link" href="/account/saved">نشانک‌های من</a>
      <a className="account-link" href="/login">ورود / عضویت</a>
      <a className="account-link" href="/newsroom">میز تحریریه</a>
      <a className="account-link" href="/submit-tip">ارسال سوژه</a>
    </nav>
  );
}
