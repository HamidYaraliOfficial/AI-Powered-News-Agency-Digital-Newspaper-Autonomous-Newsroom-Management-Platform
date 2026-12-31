import { AuthForm } from "@/components/auth-form";

export const metadata = {
  title: "ورود و عضویت | دیدبان",
  description: "ورود خوانندگان به روزنامه دیجیتال دیدبان",
};

export default function LoginPage() {
  return (
    <main className="auth-page">
      <div className="auth-brand"><a href="/">دیدبان.</a><span>روزنامهٔ دیجیتال و تحریریهٔ هوشمند</span></div>
      <AuthForm />
      <footer className="auth-page-footer">دیدبان · نسخهٔ توسعه</footer>
    </main>
  );
}
