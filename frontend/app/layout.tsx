import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "روزنامه دیجیتال | تحریریه هوشمند",
  description: "زیرساخت یکپارچه روزنامه دیجیتال و مدیریت تحریریه",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="fa" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
