import type { Metadata } from "next";
import { NewsletterSignup } from "@/components/newsletter-signup";

export const metadata: Metadata = {
  title: "خبرنامهٔ دیدبان",
  description: "عضویت با تأیید ایمیل در خبرنامهٔ روزنامهٔ دیدبان",
  robots: { index: false, follow: false },
};

export default function NewsletterPage() {
  return (
    <main className="site-shell">
      <header className="masthead">
        <a className="brand" href="/">دیدبان<span>.</span></a>
        <p className="brand-subtitle">روزنامهٔ دیجیتال</p>
      </header>
      <div className="newsletter-page-content">
        <a className="auth-back" href="/">← بازگشت به روزنامه</a>
        <NewsletterSignup />
      </div>
    </main>
  );
}
