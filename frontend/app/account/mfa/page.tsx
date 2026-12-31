import { MfaManager } from "@/components/mfa-manager";

export const metadata = {
  title: "تأیید هویت دومرحله‌ای | دیدبان",
  description: "راه‌اندازی و مدیریت TOTP و کدهای بازیابی",
};

export default function MfaSettingsPage() {
  return <MfaManager />;
}
