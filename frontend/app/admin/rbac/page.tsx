import { RBACManager } from "@/components/rbac-manager";

export const metadata = {
  title: "RBAC Administration | دیدبان",
  description: "مدیریت نقش‌ها و انتساب‌های دسترسی",
};

export default function RBACAdminPage() {
  return <RBACManager />;
}
