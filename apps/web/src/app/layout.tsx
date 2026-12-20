import type { Metadata } from "next";
import localFont from "next/font/local";
import { AppHeader } from "@/components/AppHeader";
import { BrandSplash } from "@/components/BrandSplash";
import "./globals.css";

const ploni = localFont({
  src: [
    { path: "../fonts/ploni-ultralight-aaa.woff2", weight: "200", style: "normal" },
    { path: "../fonts/ploni-light-aaa.woff2", weight: "300", style: "normal" },
    { path: "../fonts/ploni-regular-aaa.woff2", weight: "400", style: "normal" },
    { path: "../fonts/ploni-medium-aaa.woff2", weight: "500", style: "normal" },
    { path: "../fonts/ploni-demibold-aaa.woff2", weight: "600", style: "normal" },
    { path: "../fonts/ploni-bold-aaa.woff2", weight: "700", style: "normal" },
    { path: "../fonts/ploni-ultrabold-aaa.woff2", weight: "800", style: "normal" },
    { path: "../fonts/ploni-black-aaa.woff2", weight: "900", style: "normal" },
  ],
  variable: "--font-ploni",
  display: "swap",
});

const almoni = localFont({
  src: [
    { path: "../fonts/almoni-regular-aaa.woff2", weight: "400", style: "normal" },
    { path: "../fonts/almoni-medium-aaa.woff2", weight: "500", style: "normal" },
    { path: "../fonts/almoni-demibold-aaa.woff2", weight: "600", style: "normal" },
    { path: "../fonts/almoni-bold-aaa.woff2", weight: "700", style: "normal" },
    { path: "../fonts/almoni-ultrabold-aaa.woff2", weight: "800", style: "normal" },
    { path: "../fonts/almoni-black-aaa.woff2", weight: "900", style: "normal" },
  ],
  variable: "--font-almoni",
  display: "swap",
});

export const metadata: Metadata = {
  title: "BiTV",
  description: "ספריית הסרטים והסדרות האישית שלך",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="he" dir="rtl" className={`${ploni.variable} ${almoni.variable} h-full antialiased`}>
      <body className="min-h-full bg-[#141414] text-white">
        <BrandSplash />
        <AppHeader />
        <main className="min-h-screen">{children}</main>
      </body>
    </html>
  );
}
