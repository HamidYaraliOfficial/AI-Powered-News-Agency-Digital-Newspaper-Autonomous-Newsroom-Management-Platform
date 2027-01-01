import { StaffInvitationsManager } from "@/components/staff-invitations-manager";

export const metadata = {
  title: "دعوت کارکنان تحریریه | دیدبان",
  description: "مدیریت دعوت‌نامه‌های زمان‌دار و عضویت کارکنان خبرگزاری",
  robots: { index: false, follow: false },
};

export default function StaffInvitationsPage() {
  return <StaffInvitationsManager />;
}
