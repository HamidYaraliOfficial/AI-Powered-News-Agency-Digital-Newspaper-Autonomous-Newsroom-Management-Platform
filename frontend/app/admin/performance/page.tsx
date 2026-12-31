import { PerformanceDashboard } from "@/components/performance-dashboard";

export const metadata = {
  title: "شاخص‌های عملکرد تحریریه و AI | دیدبان",
  description: "گزارش محرمانهٔ عملکرد خبرنگاران، بخش‌ها، تخصیص‌ها و عامل‌های هوشمند",
  robots: { index: false, follow: false },
};

export default function PerformancePage() {
  return <PerformanceDashboard />;
}
