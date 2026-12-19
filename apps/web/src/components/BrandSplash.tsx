"use client";

import { useEffect, useState } from "react";
import { BrandMark } from "@/components/BrandLogo";

export function BrandSplash() {
  const [visible, setVisible] = useState(true);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const holdMs = reduceMotion ? 400 : 1900;
    const fadeMs = reduceMotion ? 180 : 450;

    const leaveTimer = window.setTimeout(() => setLeaving(true), holdMs);
    const hideTimer = window.setTimeout(() => setVisible(false), holdMs + fadeMs);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      window.clearTimeout(leaveTimer);
      window.clearTimeout(hideTimer);
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  useEffect(() => {
    if (!visible) {
      document.body.style.overflow = "";
    }
  }, [visible]);

  if (!visible) return null;

  return (
    <div
      className={`brand-splash ${leaving ? "brand-splash-leave" : ""}`}
      aria-hidden="true"
    >
      <BrandMark className="brand-splash-mark" />
    </div>
  );
}
