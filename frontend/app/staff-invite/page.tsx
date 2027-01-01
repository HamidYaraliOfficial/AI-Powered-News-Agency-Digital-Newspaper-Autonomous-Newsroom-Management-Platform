import { StaffInvitationAccept } from "@/components/staff-invitation-accept";

export const metadata = {
  title: "پذیرش دعوت کارکنان | دیدبان",
  description: "پذیرش امن دعوت‌نامهٔ زمان‌دار تحریریه",
  robots: { index: false, follow: false },
};

type StaffInvitePageProps = {
  searchParams: Promise<{ token?: string | string[] }>;
};

export default async function StaffInvitePage({ searchParams }: StaffInvitePageProps) {
  const params = await searchParams;
  const token = Array.isArray(params.token) ? params.token[0] ?? "" : params.token ?? "";
  return <StaffInvitationAccept token={token} />;
}
