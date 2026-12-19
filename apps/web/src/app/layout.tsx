import type { Metadata } from "next";
import { Heebo } from "next/font/google";
import { AppHeader } from "@/components/AppHeader";
import { BrandSplash } from "@/components/BrandSplash";
import "./globals.css";

const heebo = Heebo({
  subsets: ["hebrew", "latin"],
  variable: "--font-heebo",
});

export const metadata: Metadata = {
  title: "BiTV",
  description: "ספריית הסרטים והסדרות האישית שלך",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="he" dir="rtl" className={`${heebo.variable} h-full antialiased`}>
      <body className="min-h-full bg-[#141414] text-white">
        <BrandSplash />
        <AppHeader />
        <main className="min-h-screen">{children}</main>
      </body>
    </html>
  );
}
