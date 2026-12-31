import type { Metadata } from "next";
import { NewsletterTokenAction } from "@/components/newsletter-token-action";

export const metadata: Metadata = {
  title: "تأیید خبرنامه | دیدبان",
  robots: { index: false, follow: false, noarchive: true },
};

export default async function NewsletterConfirmPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  const { token } = await searchParams;
  return <NewsletterTokenAction kind="confirm" token={token ?? ""} />;
}
