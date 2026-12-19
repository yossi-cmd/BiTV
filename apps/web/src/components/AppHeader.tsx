"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { BrandWordmark } from "@/components/BrandLogo";

export function AppHeader() {
  const router = useRouter();
  const pathname = usePathname();
  const [query, setQuery] = useState("");
  const [scrolled, setScrolled] = useState(false);
  const watching = pathname.startsWith("/watch/") || pathname.startsWith("/play");

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 24);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const value = query.trim();
    if (!value) {
      router.push("/search");
      return;
    }
    router.push(`/search?q=${encodeURIComponent(value)}`);
  }

  if (watching) return null;

  return (
    <header
      className={`fixed inset-x-0 top-0 z-40 transition-colors duration-300 ${
        scrolled ? "bg-[#141414]" : "bg-gradient-to-b from-black/80 to-transparent"
      }`}
    >
      <div className="flex items-center gap-6 px-4 py-4 md:px-10">
        <Link href="/" aria-label="BiTV" className="shrink-0">
          <BrandWordmark />
        </Link>
        <nav className="hidden items-center gap-5 text-sm text-[#e5e5e5] md:flex">
          <Link href="/" className="hover:text-white">
            בית
          </Link>
          <Link href="/search" className="hover:text-white">
            חיפוש
          </Link>
        </nav>
        <form onSubmit={onSubmit} className="ms-auto w-full max-w-xs">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="חיפוש"
            className="w-full rounded-sm border border-white/20 bg-black/40 px-3 py-2 text-sm outline-none placeholder:text-[#8c8c8c] focus:border-white"
          />
        </form>
      </div>
    </header>
  );
}
