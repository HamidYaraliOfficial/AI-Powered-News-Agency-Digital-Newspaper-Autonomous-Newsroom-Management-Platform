import type { Metadata } from "next";
import { NewsletterTokenAction } from "@/components/newsletter-token-action";

export const metadata: Metadata = {
  title: "لغو اشتراک خبرنامه | دیدبان",
  robots: { index: false, follow: false, noarchive: true },
};

export default async function NewsletterUnsubscribePage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const { token } = await searchParams;
  return <NewsletterTokenAction kind="unsubscribe" token={token ?? ""} />;
}
