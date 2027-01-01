import { OperationsHealthDashboard } from "@/components/operations-health-dashboard";

export const metadata = {
  title: "پایش عملیات | دیدبان",
  description: "وضعیت workerهای تحریریه و تحویل روزانهٔ اعلان‌ها",
  robots: { index: false, follow: false },
};

export default function OperationsPage() {
  return <OperationsHealthDashboard />;
}
