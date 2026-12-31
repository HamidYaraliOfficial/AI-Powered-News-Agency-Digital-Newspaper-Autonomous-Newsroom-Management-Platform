import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.SITE_URL ?? "http://localhost:3000"),
  title: {
    default: "دیدبان | روزنامهٔ دیجیتال",
    template: "%s | دیدبان",
  },
  description: "روزنامهٔ دیجیتال با انتشار مسئولانه، نسخه‌های شفاف و تحریریهٔ مستقل",
  applicationName: "دیدبان",
  openGraph: {
    type: "website",
    siteName: "دیدبان",
    locale: "fa_IR",
  },
  alternates: {
    types: { "application/rss+xml": "/rss.xml" },
  },
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="fa" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
